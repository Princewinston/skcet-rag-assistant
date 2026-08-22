import re
import tiktoken
import logging

class StructureAwareChunker:
    def __init__(self, max_chunk_size=512, overlap=64, min_chunk_size=50):
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap
        self.min_chunk_size = min_chunk_size
        try:
            # Tokenizer approximation standard for LLMs
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self.tokenizer = None

    def count_tokens(self, text: str) -> int:
        if self.tokenizer:
            return len(self.tokenizer.encode(text, disallowed_special=()))
        return len(text) // 4

    def split_markdown_table(self, table_text: str, max_tokens: int) -> list[str]:
        lines = table_text.strip().split('\n')
        if len(lines) <= 4:
            return [table_text]
            
        header_lines = lines[:2]
        data_lines = lines[2:]
        
        chunks = []
        current_lines = list(header_lines)
        current_tokens = self.count_tokens('\n'.join(header_lines))
        
        for line in data_lines:
            l_tokens = self.count_tokens(line)
            if current_tokens + l_tokens > max_tokens and len(current_lines) > len(header_lines):
                chunks.append('\n'.join(current_lines))
                current_lines = list(header_lines)
                current_tokens = self.count_tokens('\n'.join(header_lines))
            current_lines.append(line)
            current_tokens += l_tokens
            
        if len(current_lines) > len(header_lines):
            chunks.append('\n'.join(current_lines))
            
        return chunks

    def chunk_document(self, pages: list[dict], filename: str) -> list[dict]:
        """
        Takes the full document (list of pages with text and tables) and chunks it
        intelligently, preserving structural hierarchy, headings, and metadata.
        Inspired by RAGFlow naive/paper structure-aware splitting.
        """
        chunks = []
        blocks = []
        
        current_h1 = ""
        current_h2 = ""
        current_h3 = ""
        
        # 1. Flatten document into logical sequential blocks
        for page in pages:
            page_num = page.get("page_number", 1)
            text = page.get("text", "")
            
            raw_blocks = re.split(r'\n\s*\n', text)
            for rb in raw_blocks:
                rb = rb.strip()
                if not rb:
                    continue
                
                heading_match = re.match(r'^(#{1,6})\s+(.*)', rb)
                if heading_match:
                    level = len(heading_match.group(1))
                    title = heading_match.group(2).strip()
                    if level == 1:
                        current_h1 = title
                        current_h2 = ""
                        current_h3 = ""
                    elif level == 2:
                        current_h2 = title
                        current_h3 = ""
                    elif level >= 3:
                        current_h3 = title
                        
                blocks.append({
                    "type": "heading" if heading_match else "text",
                    "content": rb,
                    "page_number": page_num,
                    "h1": current_h1,
                    "h2": current_h2,
                    "h3": current_h3
                })
                
            for tbl in page.get("tables", []):
                blocks.append({
                    "type": "table",
                    "content": tbl["text"],
                    "table_id": tbl["table_id"],
                    "page_number": page_num,
                    "h1": current_h1,
                    "h2": current_h2,
                    "h3": current_h3
                })
                
        # 2. Group blocks into token-aware chunks respecting boundaries
        current_chunk_blocks = []
        current_tokens = 0
        
        def finalize_chunk():
            nonlocal current_chunk_blocks, current_tokens
            if not current_chunk_blocks:
                return
                
            context_header = []
            first_block = current_chunk_blocks[0]
            if first_block["h1"]: context_header.append(first_block["h1"])
            if first_block["h2"]: context_header.append(first_block["h2"])
            if first_block["h3"]: context_header.append(first_block["h3"])
            
            context_str = ""
            if context_header:
                hierarchy = " > ".join(context_header)
                if first_block["type"] != "heading" or first_block["content"].replace('#', '').strip() not in hierarchy:
                    context_str = f"Context: {hierarchy}\n\n"
                    
            content_str = "\n\n".join([b["content"] for b in current_chunk_blocks])
            full_text = context_str + content_str
            
            pages_in_chunk = [b["page_number"] for b in current_chunk_blocks]
            primary_page = max(set(pages_in_chunk), key=pages_in_chunk.count) if pages_in_chunk else 1
            
            table_ids = [b["table_id"] for b in current_chunk_blocks if b["type"] == "table"]
            
            chunks.append({
                "page_number": primary_page,
                "text": full_text,
                "metadata": {
                    "document_name": filename,
                    "heading_context": " > ".join(context_header),
                    "chunk_type": "table" if table_ids else "text",
                    "table_ids": table_ids
                }
            })
            
            # Simple overlap handling (keep last text block if small enough)
            if self.overlap > 0 and len(current_chunk_blocks) > 1:
                last_block = current_chunk_blocks[-1]
                lb_tokens = self.count_tokens(last_block["content"])
                if lb_tokens <= self.overlap and last_block["type"] == "text":
                    current_chunk_blocks = [last_block]
                    current_tokens = lb_tokens
                else:
                    current_chunk_blocks = []
                    current_tokens = 0
            else:
                current_chunk_blocks = []
                current_tokens = 0

        for block in blocks:
            b_tokens = self.count_tokens(block["content"])
            
            if block["type"] == "table":
                if current_chunk_blocks and current_tokens > 0:
                    if len(current_chunk_blocks) == 1 and current_chunk_blocks[0]["type"] == "heading":
                        pass
                    else:
                        finalize_chunk()
                        
                if b_tokens > self.max_chunk_size:
                    table_chunks = self.split_markdown_table(block["content"], self.max_chunk_size)
                    for t_chunk in table_chunks:
                        sub_block = block.copy()
                        sub_block["content"] = t_chunk
                        current_chunk_blocks = [sub_block]
                        current_tokens = self.count_tokens(t_chunk)
                        finalize_chunk()
                else:
                    current_chunk_blocks.append(block)
                    current_tokens += b_tokens
                    finalize_chunk()
                continue
                
            if b_tokens > self.max_chunk_size:
                if current_chunk_blocks:
                    finalize_chunk()
                    
                sentences = re.split(r'(?<=[.!?])\s+', block["content"])
                sub_blocks = []
                sub_tokens = 0
                
                for sentence in sentences:
                    s_tokens = self.count_tokens(sentence)
                    if sub_tokens + s_tokens > self.max_chunk_size and sub_blocks:
                        chunks.append({
                            "page_number": block["page_number"],
                            "text": " ".join(sub_blocks),
                            "metadata": {
                                "document_name": filename,
                                "heading_context": " > ".join(filter(None, [block["h1"], block["h2"], block["h3"]])),
                                "chunk_type": "text_fragment"
                            }
                        })
                        sub_blocks = [sentence]
                        sub_tokens = s_tokens
                    else:
                        sub_blocks.append(sentence)
                        sub_tokens += s_tokens
                        
                if sub_blocks:
                    current_chunk_blocks = [{
                        "type": "text",
                        "content": " ".join(sub_blocks),
                        "page_number": block["page_number"],
                        "h1": block["h1"], "h2": block["h2"], "h3": block["h3"]
                    }]
                    current_tokens = sub_tokens
                continue
            
            if current_tokens + b_tokens > self.max_chunk_size:
                if len(current_chunk_blocks) == 1 and current_chunk_blocks[0]["type"] == "heading":
                    current_chunk_blocks.append(block)
                    current_tokens += b_tokens
                else:
                    finalize_chunk()
                    current_chunk_blocks.append(block)
                    current_tokens += b_tokens
            else:
                current_chunk_blocks.append(block)
                current_tokens += b_tokens
                
        if current_chunk_blocks:
            finalize_chunk()
            
        return chunks

# Keep SemanticChunker class alias to prevent breaking imports temporarily,
# but route it to our new structural logic.
class SemanticChunker(StructureAwareChunker):
    pass
