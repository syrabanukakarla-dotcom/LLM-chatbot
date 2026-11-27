import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .config import (
    CHAT_FILE,
    DOCUMENTS_FILE,
    INDEX_FILE,
    MAX_CHAT_MESSAGES,
    ensure_data_dirs,
)


_lock = threading.RLock()


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read local data file {path}: {exc}") from exc


def _write_json(path: Path, value: Any) -> None:
    ensure_data_dirs()
    temporary_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as file:
            json.dump(value, file, ensure_ascii=False, separators=(",", ":"))
            file.flush()
            os.fsync(file.fileno())
        for attempt in range(4):
            try:
                os.replace(temporary_path, path)
                return
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.1 * (attempt + 1))
    except OSError as exc:
        temporary_path.unlink(missing_ok=True)
        raise RuntimeError(f"Could not save local data file {path}: {exc}") from exc


def list_documents() -> list[dict[str, Any]]:
    with _lock:
        return _read_json(DOCUMENTS_FILE, [])


def get_document(document_id: str) -> dict[str, Any] | None:
    with _lock:
        return next(
            (doc for doc in _read_json(DOCUMENTS_FILE, []) if doc["id"] == document_id),
            None,
        )


def save_document(document: dict[str, Any]) -> None:
    with _lock:
        documents = _read_json(DOCUMENTS_FILE, [])
        documents.insert(0, document)
        _write_json(DOCUMENTS_FILE, documents)


def update_document(document_id: str, **updates: Any) -> None:
    with _lock:
        documents = _read_json(DOCUMENTS_FILE, [])
        for document in documents:
            if document["id"] == document_id:
                document.update(updates)
                _write_json(DOCUMENTS_FILE, documents)
                return
        raise RuntimeError(f"Document {document_id} no longer exists.")


def delete_document(document_id: str) -> dict[str, Any] | None:
    with _lock:
        documents = _read_json(DOCUMENTS_FILE, [])
        retained = [doc for doc in documents if doc["id"] != document_id]
        if len(retained) == len(documents):
            return None
        _write_json(DOCUMENTS_FILE, retained)
        chunks = [
            chunk
            for chunk in _read_json(INDEX_FILE, [])
            if chunk["document_id"] != document_id
        ]
        _write_json(INDEX_FILE, chunks)
        return next(doc for doc in documents if doc["id"] == document_id)


def list_chunks() -> list[dict[str, Any]]:
    with _lock:
        return _read_json(INDEX_FILE, [])


def add_chunks(new_chunks: list[dict[str, Any]]) -> None:
    with _lock:
        documents = _read_json(DOCUMENTS_FILE, [])
        active_document_ids = {document["id"] for document in documents}
        if any(chunk["document_id"] not in active_document_ids for chunk in new_chunks):
            raise RuntimeError("The document was removed before indexing finished.")
        chunks = _read_json(INDEX_FILE, [])
        chunks.extend(new_chunks)
        _write_json(INDEX_FILE, chunks)


def get_history() -> list[dict[str, Any]]:
    with _lock:
        return _read_json(CHAT_FILE, [])


def append_history(user_message: dict[str, Any], assistant_message: dict[str, Any]) -> None:
    with _lock:
        history = _read_json(CHAT_FILE, [])
        history.extend((user_message, assistant_message))
        _write_json(CHAT_FILE, history[-MAX_CHAT_MESSAGES:])


def clear_history() -> None:
    with _lock:
        _write_json(CHAT_FILE, [])
