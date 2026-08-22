import httpx
import logging
from app.core.config import settings
import asyncio

class GroqLLMService:
    _current_key_index = 0
    _client = None

    @classmethod
    def get_client(cls):
        if cls._client is None:
            limits = httpx.Limits(max_keepalive_connections=50, max_connections=100)
            cls._client = httpx.AsyncClient(limits=limits, timeout=httpx.Timeout(45.0))
        return cls._client

    @classmethod
    async def contextualize_query(cls, query: str, history: list[dict]) -> str:
        if not history:
            return query
            
        messages = [{"role": "system", "content": "Given a chat history and the latest user question, formulate a standalone question that can be understood without the chat history. Do NOT answer the question, just reformulate it if needed and otherwise return it as is."}]
        
        for msg in history[-4:]:
            messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})
            
        messages.append({"role": "user", "content": query})
        
        keys = settings.groq_api_keys
        client = cls.get_client()
        
        for idx in range(len(keys)):
            key_idx = (cls._current_key_index + idx) % len(keys)
            current_key = keys[key_idx]
            
            try:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {current_key}", "Content-Type": "application/json"},
                    json={
                        "model": settings.GROQ_MODEL,
                        "messages": messages,
                        "temperature": 0.0,
                        "max_tokens": 256
                    },
                    timeout=15.0
                )
                if resp.status_code == 429:
                    retry_after = resp.headers.get("retry-after")
                    try:
                        wait_time = float(retry_after) if retry_after else 1.0
                    except (ValueError, TypeError):
                        wait_time = 1.0
                        
                    if wait_time > 3.0:
                        logging.warning(f"Groq rate limit retry-after is too long ({wait_time}s) in contextualize_query. Skipping key.")
                        continue
                    await asyncio.sleep(wait_time)
                    continue
                resp.raise_for_status()
                data = resp.json()
                
                # Some reasoning models return content in a 'reasoning' field, handle stripping correctly
                message = data["choices"][0]["message"]
                standalone = message.get("content", "").strip()
                
                if standalone.startswith('"') and standalone.endswith('"'):
                    standalone = standalone[1:-1]
                return standalone
            except Exception as e:
                logging.warning(f"Contextualization failed on key {key_idx}: {e}")
                continue
                
        return query

    @classmethod
    async def generate_answer(cls, query: str, context_chunks: list[dict], is_aggregation: bool = False, history: list[dict] = None):
        if not context_chunks:
            return "I couldn't find this information in the provided documents.", False, {}
            
        system_prompt = (
            "You are a strict college information assistant.\n"
            "Answer questions ONLY using the provided retrieved college documents.\n"
            "Never use outside/general knowledge to answer factual college questions.\n"
            "If the evidence does not contain the answer, you MUST explicitly state exactly: 'I could not find this information in the provided documents.'\n"
            "CRITICAL DIRECTIVE ON MARKDOWN TABLES AND DATES:\n"
            "The documents contain complex Markdown tables (like Academic Calendars) with multiple columns representing different months or properties.\n"
            "RULE 1: You must strictly align the data in a row with its corresponding column header (e.g., matching a date to 'April 2026'). Count the pipe '|' separators if necessary.\n"
            "RULE 2: Do NOT infer or calculate a weekday from a date. Do NOT mix up dates or weekdays from different columns.\n"
            "RULE 3: Only mention a weekday if the retrieved document evidence explicitly and unambiguously associates that weekday with the requested event.\n"
            "RULE 4: If the table formatting makes it impossible to confidently align the column with the header, you MUST refuse to guess and EXACTLY say: 'The document evidence is ambiguous due to the table format...'\n"
            "Keep the answer clear, concise, and student-friendly.\n"
            "DO NOT output any internal reasoning, thoughts, or <think> tags. ONLY output the final direct answer.\n"
            "When answering, you MUST cite the source using the exact format: [1], [2], etc., corresponding to the Chunk ID provided in the context blocks.\n"
        )
            
        budget = 8000 if is_aggregation else 4000
        client = cls.get_client()
        
        for attempt in range(2):
            final_chunks = []
            seen_texts = set()
            current_chars = 0
            
            for i, c in enumerate(context_chunks):
                text_body = c['text'].strip()
                if text_body in seen_texts:
                    continue
                    
                meta = c.get('metadata', {})
                heading = meta.get('heading_context', 'Unknown')
                c_type = meta.get('chunk_type', 'text')
                
                chunk_repr = (
                    f"[Chunk ID: {i+1}]\n"
                    f"[Document: {c['document_name']}]\n"
                    f"[Page: {c['page_number']}]\n"
                    f"[Section: {heading}]\n"
                    f"[Type: {c_type}]\n"
                    f"{text_body}"
                )
                
                if current_chars + len(chunk_repr) > budget:
                    if current_chars == 0:
                        allowed_len = budget
                        truncated = chunk_repr[:allowed_len]
                        last_newline = truncated.rfind('\n')
                        if last_newline > 0:
                            truncated = truncated[:last_newline]
                        final_chunks.append(truncated)
                        current_chars += len(truncated)
                    break
                    
                final_chunks.append(chunk_repr)
                seen_texts.add(text_body)
                current_chars += len(chunk_repr)
                
            context_text = "\n\n---\n\n".join(final_chunks)
            messages = [{"role": "system", "content": system_prompt}]
            
            if history:
                for msg in history[-4:]:
                    messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})
            
            messages.append({"role": "user", "content": f"Context Evidence:\n{context_text}\n\nQuestion: {query}"})
            
            keys = settings.groq_api_keys
            last_exception = None
            
            for idx in range(len(keys)):
                key_idx = (cls._current_key_index + idx) % len(keys)
                current_key = keys[key_idx]
                
                try:
                    resp = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {current_key}", "Content-Type": "application/json"},
                        json={
                            "model": settings.GROQ_MODEL,
                            "messages": messages,
                            "temperature": 0.0,
                            "max_tokens": 2048
                        },
                        timeout=60.0
                    )
                    
                    if resp.status_code == 413:
                        raise httpx.HTTPStatusError("413 Payload Too Large", request=resp.request, response=resp)
                        
                    if resp.status_code == 429:
                        retry_after = resp.headers.get("retry-after")
                        try:
                            wait_time = float(retry_after) if retry_after else 2.0 * (idx + 1)
                        except (ValueError, TypeError):
                            wait_time = 2.0 * (idx + 1)
                            
                        if wait_time <= 3.0:
                            await asyncio.sleep(wait_time)
                        else:
                            logging.warning(f"Groq rate limit retry-after is too long ({wait_time}s) in generate_answer. Skipping sleep.")
                        raise httpx.HTTPStatusError("429 Too Many Requests", request=resp.request, response=resp)
                        
                    resp.raise_for_status()
                    cls._current_key_index = key_idx
                    
                    data = resp.json()
                    message = data["choices"][0]["message"]
                    answer = message.get("content", "").strip()
                    usage = data.get("usage", {})
                    tokens = {
                        "input": usage.get("prompt_tokens"),
                        "output": usage.get("completion_tokens"),
                        "total": usage.get("total_tokens")
                    }
                    
                    grounded = "couldn't find this information" not in answer.lower() and "can't comply" not in answer.lower() and "cannot comply" not in answer.lower()
                    return answer, grounded, tokens
                    
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 429:
                        last_exception = Exception("LLM_RATE_LIMIT")
                        continue
                    elif e.response.status_code == 413:
                        last_exception = Exception("LLM_PAYLOAD_TOO_LARGE")
                        break
                    else:
                        raise Exception(f"LLM Generation failed: {e}")
                except Exception as e:
                    last_exception = e
                    continue
            
            if str(last_exception) == "LLM_PAYLOAD_TOO_LARGE" and attempt == 0:
                budget = budget // 2
                continue
                
            if last_exception:
                if str(last_exception) == "LLM_PAYLOAD_TOO_LARGE":
                    raise Exception("LLM Generation failed: Payload is too large for the provider even after reduction.")
                raise last_exception
                
        raise Exception("LLM Generation failed: No valid API keys available or maximum retries reached.")
