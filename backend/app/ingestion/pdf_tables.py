import io
import uuid
import logging
import pdfplumber

def _extract_tables_as_markdown(file_bytes: bytes) -> dict:
    """Extracts tables from PDF as markdown using pdfplumber, returns mapping of page_num -> list of table dicts."""
    page_tables = {}
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                tables = page.extract_tables()
                if not tables:
                    # fallback for borderless
                    tables = page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
                    
                page_tables[page_num] = []
                for table in tables:
                    if not table: continue
                    md = []
                    for i, row in enumerate(table):
                        # clean cells (replace newlines with spaces)
                        cleaned = [str(c).replace('\\n', ' ').replace('|', '-').strip() if c else '' for c in row]
                        md.append("| " + " | ".join(cleaned) + " |")
                        if i == 0:
                            md.append("|" + "|".join(["---"] * len(cleaned)) + "|")
                    
                    if len(md) > 1: # only add if it has more than just headers
                        page_tables[page_num].append({
                            "table_id": str(uuid.uuid4()),
                            "text": "\\n".join(md)
                        })
    except Exception as e:
        logging.warning(f"pdfplumber markdown table extraction failed: {e}")
        
    return page_tables
