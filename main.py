import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag_app.config import (
    CHAT_MODEL,
    EMBED_MODEL,
    EXTRACTED_DIR,
    MAX_UPLOAD_BYTES,
    ROOT_DIR,
    SUPPORTED_EXTENSIONS,
    UPLOAD_DIR,
    ensure_data_dirs,
)
from rag_app.extractors import extract_document
from rag_app.ollama_client import OllamaError, embed_texts, ollama_status
from rag_app.rag import answer_question, build_document_chunks
from rag_app.storage import (
    add_chunks,
    append_history,
    clear_history,
    delete_document,
    get_document,
    get_history,
    list_documents,
    save_document,
    update_document,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    del _app
    ensure_data_dirs()
    for document in list_documents():
        if document.get("status") == "processing":
            update_document(
                document["id"],
                status="error",
                stage="error",
                error="Processing was interrupted when the application stopped. Re-upload this document.",
            )
    yield


app = FastAPI(
    title="Local RAG Chat",
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)
STATIC_DIR = ROOT_DIR / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
ensure_data_dirs()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


def _safe_filename(filename: str) -> str:
    name = Path(filename.replace("\\", "/")).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return name[:160] or "uploaded-document"


def _serialize_document(document: dict[str, Any]) -> dict[str, Any]:
    return {
        key: document.get(key)
        for key in (
            "id",
            "filename",
            "size",
            "status",
            "stage",
            "chunk_count",
            "uploaded_at",
            "error",
        )
    }


def _process_document(document_id: str, saved_path: Path, filename: str) -> None:
    try:
        update_document(document_id, stage="extracting", error=None)
        content = saved_path.read_bytes()
        sections = extract_document(filename, content)

        extracted_text = "\n\n".join(section["text"] for section in sections)
        extracted_path = EXTRACTED_DIR / f"{document_id}.txt"
        extracted_path.write_text(extracted_text, encoding="utf-8")

        update_document(document_id, stage="chunking")
        chunks = build_document_chunks(document_id, filename, sections)
        if not chunks:
            raise ValueError("No text chunks were created from this document.")

        update_document(document_id, stage="embedding")
        vectors = []
        for offset in range(0, len(chunks), 32):
            vectors.extend(
                embed_texts([chunk["text"] for chunk in chunks[offset : offset + 32]])
            )
        for chunk, vector in zip(chunks, vectors):
            chunk["embedding"] = vector
        update_document(document_id, stage="indexing")
        add_chunks(chunks)
        update_document(
            document_id,
            status="ready",
            stage="ready",
            chunk_count=len(chunks),
            error=None,
        )
    except Exception as exc:
        if get_document(document_id) is not None:
            update_document(document_id, status="error", stage="error", error=str(exc))


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    status = ollama_status()
    status.update({"chat_model": CHAT_MODEL, "embedding_model": EMBED_MODEL})
    return status


@app.get("/api/documents")
def documents() -> list[dict[str, Any]]:
    return [_serialize_document(document) for document in list_documents()]


@app.post("/api/documents", status_code=202)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one document.")

    for upload in files:
        filename = _safe_filename(upload.filename or "")
        if Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"{filename}: supported formats are PDF, DOCX, TXT, CSV, and Markdown.",
            )

    uploads = []
    for upload in files:
        filename = _safe_filename(upload.filename or "")
        content = await upload.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"{filename} exceeds the 25 MB per-file limit.",
            )
        if not content:
            raise HTTPException(status_code=400, detail=f"{filename} is empty.")
        uploads.append((filename, content))

    results = []
    for filename, content in uploads:
        document_id = str(uuid.uuid4())
        saved_path = UPLOAD_DIR / f"{document_id}_{filename}"
        saved_path.write_bytes(content)
        document = {
            "id": document_id,
            "filename": filename,
            "size": len(content),
            "status": "processing",
            "stage": "queued",
            "chunk_count": 0,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "error": None,
        }
        save_document(document)
        background_tasks.add_task(_process_document, document_id, saved_path, filename)
        results.append(_serialize_document(document))

    return {"documents": results}


@app.delete("/api/documents/{document_id}")
def remove_document(document_id: str) -> dict[str, str]:
    document = delete_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    for path in (
        UPLOAD_DIR / f"{document_id}_{document['filename']}",
        EXTRACTED_DIR / f"{document_id}.txt",
    ):
        path.unlink(missing_ok=True)
    return {"status": "deleted"}


@app.get("/api/history")
def history() -> list[dict[str, Any]]:
    return get_history()


@app.delete("/api/history")
def remove_history() -> dict[str, str]:
    clear_history()
    return {"status": "cleared"}


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict[str, Any]:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Enter a question.")
    if not any(document.get("status") == "ready" for document in list_documents()):
        raise HTTPException(
            status_code=409,
            detail="Upload a document and wait for indexing to finish before asking a question.",
        )
    try:
        response = answer_question(question)
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    user_message = {
        "role": "user",
        "content": question,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    assistant_message = {
        "role": "assistant",
        "content": response["answer"],
        "sources": response["sources"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    append_history(user_message, assistant_message)
    return assistant_message


