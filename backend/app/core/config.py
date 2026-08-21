from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    PROJECT_NAME: str = "College RAG System API"
    
    # Database
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    DATABASE_URL: str
    
    # Redis
    REDIS_URL: str
    
    # Groq
    GROQ_API_KEY: str
    GROQ_MODEL: str = "openai/gpt-oss-120b" # Kept configurable via .env
    
    # Security
    JWT_SECRET: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # Embeddings & Reranker
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    
    # RAG Config
    MAX_FILE_SIZE: int = 10485760 # 10MB default
    TOP_K: int = 10
    RERANK_TOP_K: int = 5
    SIMILARITY_THRESHOLD: float = 0.5



    @property
    def groq_api_keys(self) -> list[str]:
        keys = []
        if getattr(self, "GROQ_API_KEY", None):
            keys.append(self.GROQ_API_KEY)
        
        # Pydantic v2 loads extra fields as lowercase in model_dump()
        for k, v in self.model_dump().items():
            if k.lower().startswith("groq_api_key_") and isinstance(v, str) and v.strip() and v.strip() not in keys:
                keys.append(v.strip())
        return keys or [""]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="allow")


settings = Settings()
