import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "local-development-key")
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
    EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "hashing")
    TOP_K = int(os.getenv("TOP_K", "5"))
    MAX_CHUNK_CHARS = int(os.getenv("MAX_CHUNK_CHARS", "1200"))
    DATA_DIR = ROOT / "data"
    INDEX_DIR = DATA_DIR / "faiss_index"
    UPLOAD_DIR = DATA_DIR / "uploads"
