import io
from pypdf import PdfReader

class PDFError(ValueError):
    pass

def extract_pdf(data, ocr=False):
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(''):
            raise PDFError('Password-protected PDF. Upload an unlocked PDF.')
        if len(reader.pages) > 50:
            raise PDFError('PDF must contain at most 50 pages.')
        text = '\n'.join(page.extract_text() or '' for page in reader.pages).strip()
        method = 'pypdf'
        if len(text) < 40 and ocr:
            # Optional pip install pdf2image pytesseract; install Poppler and Tesseract.
            import pytesseract
            from pdf2image import convert_from_bytes
            images = [image.image for page in reader.pages for image in page.images]
            if not images:
                images = convert_from_bytes(data, dpi=150, thread_count=1, timeout=60)
            text = '\n'.join(pytesseract.image_to_string(image, timeout=30) for image in images).strip()
            method = 'ocr'
        if len(text) < 40:
            raise PDFError('No usable text found. Enable OCR for scanned PDFs or upload a text PDF.')
        return text, method
    except PDFError:
        raise
    except Exception as exc:
        raise PDFError('PDF extraction failed; file may be unreadable or OCR unavailable.') from exc
