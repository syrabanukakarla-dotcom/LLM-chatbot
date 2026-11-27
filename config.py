import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "LocalKnowledge"
DATA_DIR = Path(os.getenv("RAG_DATA_DIR", str(DEFAULT_DATA_DIR))).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
EXTRACTED_DIR = DATA_DIR / "extracted"
DOCUMENTS_FILE = DATA_DIR / "documents.json"
INDEX_FILE = DATA_DIR / "index.json"
CHAT_FILE = DATA_DIR / "chat_history.json"

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "llama3.2:latest")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
RETRIEVAL_LIMIT = 6
MAX_CHAT_MESSAGES = 200

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv", ".md", ".markdown"}


def ensure_data_dirs() -> None:
    for path in (DATA_DIR, UPLOAD_DIR, EXTRACTED_DIR):
        path.mkdir(parents=True, exist_ok=True)
