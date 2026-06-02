import hashlib
import json
import logging
import os
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

from src.config import CACHE_DIR

logger = logging.getLogger(__name__)


def extract_pdf(pdf_path: str | Path) -> list[dict]:
    """Extract text from every page of a PDF, with file-level MD5 caching."""
    pdf_path = Path(pdf_path)

    try:
        raw = pdf_path.read_bytes()
        file_hash = hashlib.md5(raw).hexdigest()
        cache_file = CACHE_DIR / f"{file_hash}.json"

        if cache_file.exists():
            logger.debug("Cache hit for %s", pdf_path.name)
            return json.loads(cache_file.read_text(encoding="utf-8"))

        pages: list[dict] = []

        # pypdf reader kept open alongside pdfplumber for fallback pages
        pypdf_reader = PdfReader(str(pdf_path))

        with pdfplumber.open(pdf_path) as pdf:
            for i, plumber_page in enumerate(pdf.pages):
                page_num = i + 1
                text = plumber_page.extract_text() or ""

                if len(text.strip()) < 30:
                    # Fall back to pypdf for pages with little/no text
                    try:
                        text = pypdf_reader.pages[i].extract_text() or ""
                    except Exception:
                        text = ""

                pages.append({"page": page_num, "text": text.strip()})

        cache_file.write_text(
            json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return pages

    except Exception as exc:
        logger.warning("Could not read PDF %s: %s", pdf_path, exc)
        return []


def load_patient(patient_folder: str | Path) -> dict[str, list[dict]]:
    """Load all PDFs in a patient folder and return a doc-name → pages mapping."""
    patient_folder = Path(patient_folder)
    pdf_files = sorted(patient_folder.glob("*.pdf"))

    docs: dict[str, list[dict]] = {}
    total_pages = 0

    for pdf_file in pdf_files:
        pages = extract_pdf(pdf_file)
        docs[pdf_file.name] = pages
        total_pages += len(pages)

    logger.info(
        "Loaded %d PDF(s), %d page(s) total from %s",
        len(docs),
        total_pages,
        patient_folder,
    )
    return docs


def search_pages(
    docs: dict[str, list[dict]], query: str, top_n: int = 5
) -> list[dict]:
    """Return the top_n pages whose text contains the most occurrences of query."""
    if not query:
        return []

    query_lower = query.lower()
    results: list[dict] = []

    for filename, pages in docs.items():
        for page in pages:
            text = page.get("text", "")
            hits = text.lower().count(query_lower)
            if hits > 0:
                results.append(
                    {
                        "doc": filename,
                        "page": page["page"],
                        "text": text,
                        "hits": hits,
                    }
                )

    results.sort(key=lambda r: r["hits"], reverse=True)
    return results[:top_n]
