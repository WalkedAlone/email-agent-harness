"""Minimal local OCR HTTP service compatible with the harness attachment pipeline."""

from __future__ import annotations

import io

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from PIL import Image
import pytesseract

try:  # PyMuPDF >= 1.24 exposes the `pymupdf` module name.
    import pymupdf
except ImportError:  # pragma: no cover - older PyMuPDF releases
    import fitz as pymupdf

app = FastAPI(title="Enterprise Email Harness Local OCR")


def _looks_like_pdf(content: bytes, filename: str, content_type: str) -> bool:
    return (
        content.startswith(b"%PDF")
        or filename.lower().endswith(".pdf")
        or content_type.lower() == "application/pdf"
    )


def _ocr_image(image: Image.Image, lang: str) -> str:
    return pytesseract.image_to_string(image, lang=lang)


def _ocr_pdf(content: bytes, lang: str, max_pages: int) -> tuple[str, int]:
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Invalid PDF file: {exc}") from exc
    try:
        page_count = int(document.page_count)
        if max_pages > 0 and page_count > max_pages:
            raise HTTPException(
                status_code=400,
                detail=f"PDF has {page_count} pages, exceeding the limit of {max_pages}.",
            )
        texts: list[str] = []
        for page in document:
            pixmap = page.get_pixmap(dpi=200, alpha=False)
            image = Image.open(io.BytesIO(pixmap.tobytes("png")))
            try:
                texts.append(_ocr_image(image, lang))
            finally:
                image.close()
        return "\n\n".join(texts).strip(), page_count
    finally:
        document.close()


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ocr")
async def recognize(
    file: UploadFile = File(...),
    language: str = Form("ch"),
    max_pages: int = Form(100),
) -> dict[str, object]:
    data = await file.read()
    filename = file.filename or "attachment"
    content_type = file.content_type or "application/octet-stream"
    lang = "chi_sim+eng" if language.lower().startswith("ch") else "eng"
    if _looks_like_pdf(data, filename, content_type):
        text, pages = _ocr_pdf(data, lang, max_pages)
    else:
        try:
            image = Image.open(io.BytesIO(data))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}") from exc
        try:
            text = _ocr_image(image, lang)
            pages = 1
        finally:
            image.close()
    return {
        "text": text.strip(),
        "pages": pages,
        "provider": "tesseract",
        "model": lang,
    }
