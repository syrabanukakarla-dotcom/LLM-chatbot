import csv
import io
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from .config import SUPPORTED_EXTENSIONS


def extract_document(filename: str, content: bytes) -> list[dict[str, Any]]:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {extension or 'no extension'}.")
    if extension == ".pdf":
        sections = _extract_pdf(content)
    elif extension == ".docx":
        sections = _extract_docx(content)
    elif extension == ".csv":
        sections = _extract_csv(content)
    else:
        sections = _extract_text(content)

    sections = [
        {"text": _clean_text(section["text"]), "page": section.get("page")}
        for section in sections
        if _clean_text(section["text"])
    ]
    if not sections:
        raise ValueError("No readable text was found in this document.")
    return sections


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _extract_text(content: bytes) -> list[dict[str, Any]]:
    return [{"text": _decode_text(content)}]


def _extract_csv(content: bytes) -> list[dict[str, Any]]:
    rows = csv.reader(io.StringIO(_decode_text(content)))
    lines = [" | ".join(cell.strip() for cell in row) for row in rows]
    return [{"text": "\n".join(line for line in lines if line.strip())}]


def _extract_docx(content: bytes) -> list[dict[str, Any]]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            xml_content = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("The DOCX file is invalid or missing its document body.") from exc

    root = ElementTree.fromstring(xml_content)
    namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    body = root.find("w:body", namespace)
    if body is None:
        return []

    paragraphs = []
    for element in body:
        if element.tag.endswith("}p"):
            text = "".join(
                node.text or ""
                for node in element.iter()
                if node.tag.endswith("}t")
            )
            if text.strip():
                paragraphs.append(text)
        elif element.tag.endswith("}tbl"):
            for row in element.findall("w:tr", namespace):
                cells = []
                for cell in row.findall("w:tc", namespace):
                    cell_text = "".join(
                        node.text or ""
                        for node in cell.iter()
                        if node.tag.endswith("}t")
                    )
                    cells.append(cell_text.strip())
                if any(cells):
                    paragraphs.append(" | ".join(cells))
    return [{"text": "\n".join(paragraphs)}]


def _extract_pdf(content: bytes) -> list[dict[str, Any]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "PDF support requires pypdf. Install the project requirements with "
            "`python -m pip install -r requirements.txt`."
        ) from exc

    try:
        document = PdfReader(io.BytesIO(content))
        return [
            {"text": page.extract_text() or "", "page": page_number}
            for page_number, page in enumerate(document.pages, start=1)
        ]
    except Exception as exc:
        raise ValueError(f"Could not read this PDF: {exc}") from exc


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
