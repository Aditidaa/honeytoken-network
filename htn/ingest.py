"""Turn an uploaded file (.txt / .md / .docx / text-based .pdf) into plain text."""
import io


def extract_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs)
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        text = "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)
        if not text.strip():
            raise ValueError("PDF has no selectable text (scanned PDFs are out of scope; use a text PDF)")
        return text
    return data.decode("utf-8", errors="replace")
