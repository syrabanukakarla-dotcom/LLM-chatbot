# Local Knowledge — private document chat

A locally hosted retrieval-augmented generation (RAG) website for asking questions about PDF, DOCX, TXT, CSV, and Markdown files. The browser talks only to this local FastAPI server. The server extracts text, creates embeddings through the local Ollama API, ranks document chunks in Python, and sends retrieved excerpts to `llama3.2:latest` for answers.

## Architecture

- **Frontend:** static HTML, CSS, and JavaScript served by FastAPI.
- **Answer generation:** Ollama's local `/api/chat` API with `llama3.2:latest`.
- **Embeddings:** Ollama's local `/api/embed` API with the separate `nomic-embed-text` model. Llama 3.2 is not used as an embedding model and is not replaced.
- **Retrieval:** cosine similarity calculated in Python using in-memory lists.
- **Persistence:** originals, extracted text, vectors, metadata, and conversation history are stored under `%LOCALAPPDATA%\LocalKnowledge` by default, outside this OneDrive-backed project folder. Set `RAG_DATA_DIR` to use another local folder.
- **No database:** the app does not use SQLite, ChromaDB, or another database.

All document processing and model calls are local. The interface uses system fonts and makes no external network requests.

## Project structure

```text
.
├── main.py
├── rag_app/
│   ├── __init__.py
│   ├── config.py
│   ├── extractors.py
│   ├── ollama_client.py
│   ├── rag.py
│   └── storage.py
├── static/
│   ├── app.js
│   ├── index.html
│   └── styles.css
├── tests/
│   ├── test_extractors.py
│   └── test_rag.py
├── requirements.txt
└── README.md
```

## Installation and startup (Windows PowerShell)

Ollama and `llama3.2:latest` are already installed on this computer. Install the separate embedding model once; this does not remove or replace Llama:

```powershell
ollama pull nomic-embed-text
ollama list
```

Set up the Python environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell prevents environment activation, either allow it for the current terminal with `Set-ExecutionPolicy -Scope Process Bypass`, or use the interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run the app:

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Keep Ollama running while using the app. Uploaded files and indexed data persist under `%LOCALAPPDATA%\LocalKnowledge`; deleting that folder removes the local application data.

Optional environment settings:

```powershell
$env:OLLAMA_URL = "http://127.0.0.1:11434"
$env:OLLAMA_CHAT_MODEL = "llama3.2:latest"
$env:OLLAMA_EMBED_MODEL = "nomic-embed-text"
# Optional alternate local data location (choose a folder outside cloud sync):
$env:RAG_DATA_DIR = "D:\LocalRAGData"
```

## Check Ollama and models

```powershell
ollama list
ollama run llama3.2:latest "Reply with: local model ready"
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

The website's lower-left model status checks Ollama and whether both model names appear in its local model list. The embedding model is required for indexing and semantic retrieval. If the status says it is missing, run `ollama pull nomic-embed-text` and retry. The app does not download models or send files to a remote service.

## How RAG works

1. A selected file is saved locally and its processing state appears in the library.
2. The backend extracts PDF pages with pypdf; reads DOCX paragraphs and tables from the document XML; and handles text, Markdown, and CSV with Python's standard library.
3. Extracted text is split into overlapping chunks. Ollama creates an embedding for each chunk, and the text, vector, filename, and page metadata are written to the local JSON index.
4. On every question, the app embeds the current question (plus recent user questions for follow-up context), scores all indexed chunks with cosine similarity, and selects the best matches.
5. The selected excerpts are sent with recent chat turns to the local Llama model. The answer UI displays the model's `[S1]`-style citations and source excerpts. When no documents are indexed, the app asks the user to upload one rather than generating an unsupported answer.

Documents are limited to 25 MB each. Scanned PDFs without an embedded text layer need OCR before uploading; this app does not perform OCR.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The tests cover chunk splitting/overlap and cosine ranking without requiring Ollama.

## Troubleshooting

- **Ollama is not running:** start the Ollama application and check `Invoke-RestMethod http://127.0.0.1:11434/api/tags`.
- **Chat model missing:** run `ollama pull llama3.2:latest`. This keeps the same model name required by the app.
- **Embedding model missing / indexing fails:** run `ollama pull nomic-embed-text`, then upload the document again if it was marked as failed.
- **PDF support unavailable:** activate the project virtual environment and run `python -m pip install -r requirements.txt`.
- **Document says “No readable text”:** confirm it contains selectable text. Scanned/image-only PDFs require OCR outside this app.
- **Port 8000 is occupied:** start Uvicorn with another port, for example `python -m uvicorn main:app --host 127.0.0.1 --port 8001`.
- **Change the data location:** set `RAG_DATA_DIR` before starting the server. Existing files are not moved automatically.
