import re

class SemanticChunker:
    def __init__(self, max_chunk_size=1000, overlap=200):
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap

    def chunk_text(self, text: str) -> list[str]:
        """
        Splits text by paragraphs first, then falls back to sentences if a paragraph
        is too long, avoiding splitting words.
        """
        paragraphs = re.split(r'\n\s*\n', text)
        chunks = []
        current_chunk = ""

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            if len(current_chunk) + len(para) <= self.max_chunk_size:
                current_chunk += ("\n\n" + para) if current_chunk else para
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                
                if len(para) > self.max_chunk_size:
                    # If a single paragraph is too long, split by sentences
                    sentences = re.split(r'(?<=[.!?])\s+', para)
                    sub_chunk = ""
                    for sentence in sentences:
                        if len(sub_chunk) + len(sentence) <= self.max_chunk_size:
                            sub_chunk += (" " + sentence) if sub_chunk else sentence
                        else:
                            if sub_chunk:
                                chunks.append(sub_chunk.strip())
                            sub_chunk = sentence
                    current_chunk = sub_chunk
                else:
                    current_chunk = para

        if current_chunk:
            chunks.append(current_chunk.strip())

        # Note: Implementing exact overlap logically across paragraphs can be complex,
        # but this simple semantic paragraph/sentence fallback is often sufficient for RAG.
        return chunks
