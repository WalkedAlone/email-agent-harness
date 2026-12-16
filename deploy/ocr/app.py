"""Minimal local OCR HTTP service compatible with the harness attachment pipeline."""

from __future__ import annotations

import io

from fastapi import FastAPI, File, Form, UploadFile
from PIL import Image
import pytesseract

app = FastAPI(title="Enterprise Email Harness Local OCR")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ocr")
async def recognize(
    file: UploadFile = File(...),
    language: str = Form("ch"),
) -> dict[str, object]:
    data = await file.read()
    image = Image.open(io.BytesIO(data))
    lang = "chi_sim+eng" if language.lower().startswith("ch") else "eng"
    text = pytesseract.image_to_string(image, lang=lang)
    return {
        "text": text.strip(),
        "pages": 1,
        "provider": "tesseract",
        "model": lang,
    }
