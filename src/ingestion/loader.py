from dataclasses import dataclass
from pathlib import Path

@dataclass
class Page:
    text: str
    page: int
    source: str

def load_document(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        pages = [Page(p.extract_text() or "", i, path.name) for i, p in enumerate(PdfReader(str(path)).pages, 1)]
        if not any(p.text.strip() for p in pages):
            raise ValueError(f"No extractable text in {path.name}; it may be scanned, run OCR")
        return pages
    if suffix in {".txt", ".md"}:
        return [Page(path.read_text(encoding="utf-8"), 1, path.name)]
    raise ValueError(f"Unsupported file type: {suffix}")

def load_directory(directory):
    paths = sorted((p for p in Path(directory).iterdir() if p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".md"}), key=lambda p: p.name.lower())
    return [page for path in paths for page in load_document(path)]
