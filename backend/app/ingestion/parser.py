import io
import fitz # PyMuPDF
import docx
from PIL import Image
import numpy as np

class DocumentParser:
    _reader = None

    @classmethod
    def get_ocr_reader(cls):
        if cls._reader is None:
            import easyocr
            # Load model only once
            cls._reader = easyocr.Reader(['en'], gpu=False)
        return cls._reader

    @staticmethod
    def parse_pdf(file_bytes: bytes) -> list[dict]:
        """
        Parses a PDF file and returns a list of pages with text.
        Falls back to easyocr for scanned pages.
        """
        pages = []
        try:
            pdf_document = fitz.open(stream=file_bytes, filetype="pdf")
            for page_num in range(len(pdf_document)):
                page = pdf_document[page_num]
                text = page.get_text("text").strip()
                
                # If text is too short, assume scanned and try OCR
                if len(text) < 50:
                    try:
                        pix = page.get_pixmap()
                        img_bytes = pix.tobytes("png")
                        
                        reader = DocumentParser.get_ocr_reader()
                        results = reader.readtext(img_bytes, detail=0)
                        ocr_text = " ".join(results).strip()
                        
                        if ocr_text:
                            text = ocr_text
                    except Exception as e:
                        import logging
                        logging.warning(f"Warning: OCR failed. Skipping OCR for page {page_num+1}. Error: {e}")
                
                if text:
                    pages.append({
                        "page_number": page_num + 1,
                        "text": text
                    })
        except Exception as e:
            raise Exception(f"Failed to parse PDF: {str(e)}")
            
        return pages

    @staticmethod
    def parse_docx(file_bytes: bytes) -> list[dict]:
        """
        Parses a DOCX file. Treats it as one continuous document for simplicity,
        or splits by paragraphs. Since DOCX doesn't have fixed 'pages', we map to page 1.
        """
        try:
            doc = docx.Document(io.BytesIO(file_bytes))
            full_text = []
            for para in doc.paragraphs:
                if para.text.strip():
                    full_text.append(para.text.strip())
            
            # Combine paragraphs into a single text block
            text = "\n\n".join(full_text)
            if not text:
                return []
                
            return [{"page_number": 1, "text": text}]
        except Exception as e:
            raise Exception(f"Failed to parse DOCX: {str(e)}")
