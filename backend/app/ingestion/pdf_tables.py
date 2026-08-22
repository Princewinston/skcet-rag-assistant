import io
import uuid
import logging
import pdfplumber
import re

def clean_text(text: str) -> str:
    if not text: return ''
    return re.sub(r'\s+', ' ', text.replace('\n', ' ').replace('|', '-')).strip()

def _extract_tables_as_markdown(file_bytes: bytes) -> dict:
    """Extracts tables from PDF as markdown using pdfplumber, resolving row/col spans via spatial unmerging."""
    page_tables = {}
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                tables = page.find_tables()
                if not tables:
                    tables = page.find_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
                
                page_tables[page_num] = []
                for table in tables:
                    extracted = table.extract()
                    if not extracted or not table.rows:
                        continue
                    
                    rows = len(table.rows)
                    if rows == 0: continue
                    cols = len(table.rows[0].cells)
                    if cols == 0: continue
                    
                    # Compute spatial centers of rows and columns from unmerged cells
                    col_centers = [0] * cols
                    for j in range(cols):
                        for i in range(rows):
                            cell = table.rows[i].cells[j]
                            if cell is not None:
                                # Ensure it doesn't span right to get accurate col center
                                if j == cols - 1 or table.rows[i].cells[j+1] is not None:
                                    col_centers[j] = (cell[0] + cell[2]) / 2
                                    break
                                    
                    row_centers = [0] * rows
                    for i in range(rows):
                        for j in range(cols):
                            cell = table.rows[i].cells[j]
                            if cell is not None:
                                # Ensure it doesn't span down to get accurate row center
                                if i == rows - 1 or table.rows[i+1].cells[j] is not None:
                                    row_centers[i] = (cell[1] + cell[3]) / 2
                                    break
                    
                    # Fill grid
                    filled = [[''] * cols for _ in range(rows)]
                    for i in range(rows):
                        for j in range(cols):
                            cell = table.rows[i].cells[j]
                            if cell is not None:
                                text = clean_text(extracted[i][j])
                                # Propagate text to all grid cells falling inside this bounding box
                                for r in range(i, rows):
                                    if not (cell[1] <= row_centers[r] <= cell[3]):
                                        continue
                                    for c in range(j, cols):
                                        if not (cell[0] <= col_centers[c] <= cell[2]):
                                            continue
                                        filled[r][c] = text
                                        
                    # Convert filled grid to markdown
                    md = []
                    for i, row_data in enumerate(filled):
                        md.append("| " + " | ".join(row_data) + " |")
                        if i == 0:
                            md.append("|" + "|".join(["---"] * len(row_data)) + "|")
                            
                    if len(md) > 1:
                        page_tables[page_num].append({
                            "table_id": str(uuid.uuid4()),
                            "text": "\n".join(md)
                        })
    except Exception as e:
        logging.warning(f"pdfplumber markdown table extraction failed: {e}")
        
    return page_tables
