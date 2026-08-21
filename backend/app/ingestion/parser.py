import os
import tempfile
import uuid
import io
import fitz  # PyMuPDF
import docx
import pdfplumber
from PIL import Image
import numpy as np
import logging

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
    def _extract_tables_semantically(file_bytes: bytes, page_num: int) -> tuple[str, list]:
        """
        Uses pdfplumber to extract tables and converts them into semantic natural language sentences
        so that embedding models can understand the row/column relationships natively.
        """
        try:
            semantic_sentences = []
            table_bboxes = []
            tables_data = []
            import uuid
            
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                if page_num >= len(pdf.pages):
                    return "", []
                    
                page = pdf.pages[page_num]
                
                # Find tables using borders
                tables = page.find_tables()
                if not tables:
                    # Fallback to text alignment strategy for borderless tables
                    tables = page.find_tables(table_settings={'vertical_strategy': 'text', 'horizontal_strategy': 'text'})
                
                for t_idx, table in enumerate(tables):
                    table_bboxes.append(table.bbox)
                    extracted = table.extract()
                    
                    cleaned = []
                    for row in extracted:
                        cleaned_row = [str(cell) if cell is not None else '' for cell in row]
                        cleaned.append(cleaned_row)
                        
                    if not cleaned: continue
                    
                    semantic_sentences = []
                    # Simple heuristic to find data rows vs headers
                    header_end_idx = 0
                    for i, row in enumerate(cleaned):
                        has_numbers = False
                        for cell in row[1:]:
                            if any(char.isdigit() for char in cell):
                                has_numbers = True
                                break
                        if has_numbers:
                            header_end_idx = i
                            break
                            
                    if header_end_idx == 0:
                        header_end_idx = 1 # fallback
                        
                    headers = cleaned[:header_end_idx]
                    data_rows = cleaned[header_end_idx:]
                    
                    # Forward-fill horizontally for merged header cells (e.g., OC spanning two columns)
                    for r in headers:
                        last_val = ''
                        for c_idx in range(len(r)):
                            if r[c_idx].strip():
                                last_val = r[c_idx].strip().replace('\n', ' ')
                                r[c_idx] = last_val
                            else:
                                r[c_idx] = last_val
                                
                    # Create composite headers (combining multiple header rows)
                    composite_headers = []
                    for c_idx in range(len(cleaned[0])):
                        parts = []
                        for r in headers:
                            if r[c_idx].strip() and r[c_idx].strip() not in parts:
                                parts.append(r[c_idx].strip())
                        composite_headers.append(' '.join(parts))
                        
                    # Forward-fill vertically for left-most columns (e.g., Branch name spanning rows)
                    for r_idx in range(len(data_rows)):
                        for c_idx in range(min(2, len(data_rows[r_idx]))):
                            if not data_rows[r_idx][c_idx].strip() and r_idx > 0:
                                data_rows[r_idx][c_idx] = data_rows[r_idx-1][c_idx]
                    
                    # Group values by entity + category
                    records = {}
                    
                    for row in data_rows:
                        if not any(c.strip() for c in row): continue
                        
                        entity = row[0].strip() if len(row) > 0 else ''
                        sub_entity = row[1].strip() if len(row) > 1 else ''
                        
                        metric = 'Value'
                        prefix_parts = []
                        if entity: prefix_parts.append(entity.replace('\n', ' '))
                        
                        clean_sub = sub_entity.replace('\n', ' ').lower()
                        if sub_entity and clean_sub not in ['cut off mark', 'rank', 'cut off']:
                            prefix_parts.append(sub_entity.replace('\n', ' '))
                        elif sub_entity:
                            metric = sub_entity.replace('\n', ' ')
                            
                        entity_str = ' - '.join(prefix_parts)
                        if not entity_str:
                            continue
                            
                        for c_idx in range(2, len(row)):
                            val = row[c_idx].strip()
                            if val and val != '-':
                                col_name = composite_headers[c_idx] if c_idx < len(composite_headers) else f'Col {c_idx}'
                                
                                # Heuristics for Cut-off tables
                                if 'HIGHEST' in col_name.upper(): type_str = 'Highest'
                                elif 'LOWEST' in col_name.upper(): type_str = 'Lowest'
                                else: type_str = col_name
                                
                                cat = col_name.replace('HIGHEST', '').replace('LOWEST', '').replace('CUT OFF MARKS', '').strip()
                                
                                key = f"{entity_str}|{cat}|{metric}"
                                if key not in records:
                                    records[key] = {
                                        "branch": entity_str,
                                        "category": cat,
                                        "metric": metric,
                                        "values": {}
                                    }
                                records[key]["values"][type_str] = val
                    
                    for key, rec in records.items():
                        semantic = f"Branch: {rec['branch']}\nCategory: {rec['category']}\nMetric: {rec['metric']}\n"
                        for t_str, val in rec["values"].items():
                            semantic += f"{t_str}: {val}\n"
                        # We don't have filename/page here easily, it will be added by citation metadata in the LLM context anyway, 
                        # but we'll include it explicitly later if needed.
                        semantic_sentences.append(semantic.strip())
                                
                    if semantic_sentences:
                        tables_data.append({
                            "table_id": str(uuid.uuid4()),
                            "text": "\n".join(semantic_sentences)
                        })
                            
            return tables_data, table_bboxes
        except Exception as e:
            logging.warning(f"pdfplumber table extraction failed: {e}")
            return [], []


    @staticmethod
    def _parse_pdf_docling(file_bytes: bytes) -> list[dict]:
        try:
            from docling.document_converter import DocumentConverter
            import logging
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(file_bytes)
                tmp_path = tmp.name
                
            try:
                conv = DocumentConverter()
                res = conv.convert(tmp_path)
                doc = res.document
                
                pages = {}
                for i in range(1, len(doc.pages) + 1):
                    pages[i] = {'page_number': i, 'text': '', 'tables': []}
                    
                for t in getattr(doc, 'texts', []):
                    prov = t.prov[0] if getattr(t, 'prov', []) else None
                    page_no = prov.page_no if prov else 1
                    if page_no in pages:
                        pages[page_no]['text'] += t.text + '\n\n'
                        
                for tab in getattr(doc, 'tables', []):
                    prov = tab.prov[0] if getattr(tab, 'prov', []) else None
                    page_no = prov.page_no if prov else 1
                    if page_no in pages:
                        pages[page_no]['tables'].append({
                            'table_id': str(uuid.uuid4()),
                            'text': tab.export_to_markdown(doc=doc)
                        })
                        
                # Filter out empty pages
                result = []
                for p_num in sorted(pages.keys()):
                    p = pages[p_num]
                    p['text'] = p['text'].strip()
                    if p['text'] or p['tables']:
                        result.append(p)
                return result
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
        except Exception as e:
            import logging
            logging.warning(f"Docling parser failed: {e}")
            return []

    @staticmethod
    def parse_pdf(file_bytes: bytes) -> list[dict]:
        import logging
        logging.info("Attempting structured parsing with Docling...")
        
        pages = DocumentParser._parse_pdf_docling(file_bytes)
        
        # EXPERIMENTAL: Replace Docling's tables with pdfplumber's markdown tables
        # because Docling's vision models often misalign complex 6-column spanning tables (like Academic Calendars).
        from app.ingestion.pdf_tables import _extract_tables_as_markdown
        plumber_tables = _extract_tables_as_markdown(file_bytes)
        
        for p in pages:
            page_num = p.get('page_number', 1)
            if page_num in plumber_tables and plumber_tables[page_num]:
                p['tables'] = plumber_tables[page_num]
        
        total_text_len = sum(len(p.get('text', '')) for p in pages)
        total_tables = sum(len(p.get('tables', [])) for p in pages)
        
        # If Docling successfully extracted structural data, use it.
        # Otherwise, if it's a scanned PDF or Docling failed, fallback to OCR/PyMuPDF
        if total_text_len > 100 or total_tables > 0:
            logging.info("Docling parsed successfully (tables enhanced with pdfplumber).")
            return pages
            
        logging.warning("Docling returned insufficient data. Falling back to PyMuPDF + OCR.")
        return DocumentParser._parse_pdf_fallback(file_bytes)

    @staticmethod
    def _parse_pdf_fallback(file_bytes: bytes) -> list[dict]:
        """
        Parses a PDF file and returns a list of pages with text.
        Extracts tables into semantic sentences and isolates them from normal text.
        Falls back to easyocr for scanned pages.
        """
        pages = []
        try:
            pdf_document = fitz.open(stream=file_bytes, filetype="pdf")
            for page_num in range(len(pdf_document)):
                page = pdf_document[page_num]
                
                # 1. Extract semantic tables using pdfplumber
                tables_data, table_bboxes = DocumentParser._extract_tables_semantically(file_bytes, page_num)
                
                # 2. Extract normal text, excluding table bounding boxes using PyMuPDF
                blocks = page.get_text("blocks")
                normal_text_parts = []
                
                for b in blocks:
                    bbox = b[:4]
                    block_text = b[4].strip()
                    
                    in_table = False
                    rect1 = fitz.Rect(bbox)
                    for tb in table_bboxes:
                        rect2 = fitz.Rect(tb) # tb is (x0, top, x1, bottom) from pdfplumber, same coordinate system
                        if rect1.intersects(rect2):
                            in_table = True
                            break
                    
                    if not in_table and block_text:
                        normal_text_parts.append(block_text)
                
                final_text = "\n\n".join(normal_text_parts)
                
                # If everything is too short, assume scanned and try OCR
                if len(final_text) < 50 and not tables_data:
                    try:
                        pix = page.get_pixmap()
                        img_bytes = pix.tobytes("png")
                        
                        reader = DocumentParser.get_ocr_reader()
                        results = reader.readtext(img_bytes, detail=0)
                        ocr_text = " ".join(results).strip()
                        
                        if ocr_text:
                            final_text = ocr_text
                    except Exception as e:
                        logging.warning(f"Warning: OCR failed. Skipping OCR for page {page_num+1}. Error: {e}")
                
                if final_text or tables_data:
                    pages.append({
                        "page_number": page_num + 1,
                        "text": final_text.strip(),
                        "tables": tables_data
                    })
        except Exception as e:
            raise Exception(f"Failed to parse PDF: {str(e)}")
            
        return pages

    @staticmethod
    def parse_docx(file_bytes: bytes) -> list[dict]:
        try:
            doc = docx.Document(io.BytesIO(file_bytes))
            full_text = []
            for para in doc.paragraphs:
                if para.text.strip():
                    full_text.append(para.text.strip())
            
            text = "\n\n".join(full_text)
            if not text:
                return []
                
            return [{"page_number": 1, "text": text}]
        except Exception as e:
            raise Exception(f"Failed to parse DOCX: {str(e)}")
