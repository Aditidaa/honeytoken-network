"""Optional OCR so screenshots of a leak can be traced.
Needs `pillow`, `pytesseract` and the Tesseract binary."""
import io


def image_to_text(data: bytes) -> str:
    try:
        from PIL import Image
        import pytesseract
    except ImportError as e:
        raise RuntimeError("OCR needs: pip install pillow pytesseract and the tesseract binary") from e
    return pytesseract.image_to_string(Image.open(io.BytesIO(data)))
