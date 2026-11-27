import math
import re
from typing import Any

from .config import CHUNK_OVERLAP, CHUNK_SIZE, RETRIEVAL_LIMIT
from .ollama_client import embed_texts, generate_answer
from .storage import get_history, list_chunks


def split_text(text: str, max_chars: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    if max_chars < 1 or overlap < 0 or overlap >= max_chars:
        raise ValueError("Chunk size must be positive and overlap must be smaller than it.")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []

    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            preferred_start = start + int(max_chars * 0.6)
            boundary = max(
                text.rfind(separator, preferred_start, end)
                for separator in (". ", "? ", "! ", "; ", ", ", " ")
            )
            if boundary >= preferred_start:
                end = boundary + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        next_start = max(start + 1, end - overlap)
        while next_start < end and text[next_start].isspace():
            next_start += 1
        start = next_start
    return chunks


def build_document_chunks(
    document_id: str,
    filename: str,
    sections: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    chunks = []
    chunk_number = 0
    for section in sections:
        for text in split_text(section["text"]):
            chunks.append(
                {
                    "id": f"{document_id}:{chunk_number}",
                    "document_id": document_id,
                    "filename": filename,
                    "page": section.get("page"),
                    "chunk_number": chunk_number,
                    "text": text,
                }
            )
            chunk_number += 1
    return chunks


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)


def retrieve(question: str, history: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    chunks = list_chunks()
    if not chunks:
        return []

    recent_questions = [
        item["content"]
        for item in (history or [])[-6:]
        if item.get("role") == "user" and isinstance(item.get("content"), str)
    ]
    retrieval_query = "\n".join(recent_questions + [question])
    query_embedding = embed_texts([retrieval_query])[0]

    scored = []
    for chunk in chunks:
        score = cosine_similarity(query_embedding, chunk["embedding"])
        scored.append((score, chunk))
    scored.sort(key=lambda result: result[0], reverse=True)

    results = []
    document_counts: dict[str, int] = {}
    for score, chunk in scored:
        document_id = chunk["document_id"]
        if document_counts.get(document_id, 0) >= 2:
            continue
        document_counts[document_id] = document_counts.get(document_id, 0) + 1
        results.append({**chunk, "score": score})
        if len(results) >= RETRIEVAL_LIMIT:
            break
    return results


def format_context(sources: list[dict[str, Any]]) -> str:
    excerpts = []
    for index, source in enumerate(sources, start=1):
        page = f", page {source['page']}" if source.get("page") else ""
        excerpts.append(
            f"[S{index}] Source: {source['filename']}{page}\n{source['text']}"
        )
    return "\n\n".join(excerpts)


def answer_question(question: str) -> dict[str, Any]:
    history = get_history()
    sources = retrieve(question, history)
    if not sources:
        answer = (
            "I couldn't find any indexed document content to answer from. "
            "Upload a readable document and wait for indexing to finish."
        )
    else:
        answer = generate_answer(question, format_context(sources), history)

    public_sources = [
        {
            "label": f"S{index}",
            "filename": source["filename"],
            "page": source.get("page"),
            "text": source["text"],
            "score": round(source["score"], 4),
        }
        for index, source in enumerate(sources, start=1)
    ]
    return {"answer": answer, "sources": public_sources}
