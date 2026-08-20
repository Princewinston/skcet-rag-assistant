import uuid
from sqlalchemy import Column, String, Integer, DateTime, Boolean, ForeignKey, Float, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from datetime import datetime
from app.database.connection import Base

class Document(Base):
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String, nullable=False)
    file_hash = Column(String, unique=True, index=True)
    document_type = Column(String) # e.g., academic_regulations
    academic_year = Column(String)
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String, default="UPLOADED") # UPLOADED, PROCESSING, COMPLETED, FAILED
        
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False)
    page_number = Column(Integer)
    section = Column(String)
    text_content = Column(Text, nullable=False)
    
    # We will use 384 dimensions for BAAI/bge-small-en-v1.5
    embedding = Column(Vector(384))
    
    # Metadata for filtering
    metadata_ = Column("metadata", JSONB) 
    
    document = relationship("Document", back_populates="chunks")

class QueryLog(Base):
    __tablename__ = "rag_query_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    is_answerable = Column(Boolean, nullable=True)
    is_refusal = Column(Boolean, nullable=True)
    refusal_reason = Column(Text, nullable=True)
    
    # Metadata Logging
    requested_entities = Column(JSONB, nullable=True)
    detected_category = Column(String, nullable=True)
    detected_metric = Column(String, nullable=True)
    entity_coverage_percent = Column(Float, nullable=True)
    
    retrieved_chunk_count = Column(Integer, default=0)
    final_chunk_count = Column(Integer, default=0)
    
    response_time_ms = Column(Float, nullable=True)
    embedding_time_ms = Column(Float, nullable=True)
    retrieval_time_ms = Column(Float, nullable=True)
    reranking_time_ms = Column(Float, nullable=True)
    llm_time_ms = Column(Float, nullable=True)
    
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    retrievals = relationship("RetrievalLog", back_populates="query_log", cascade="all, delete-orphan")

class RetrievalLog(Base):
    __tablename__ = "rag_retrieval_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    query_log_id = Column(UUID(as_uuid=True), ForeignKey("rag_query_logs.id"), nullable=False)
    
    # Allowed to be null because composite table chunks don't map to a single UUID
    chunk_id = Column(UUID(as_uuid=True), ForeignKey("document_chunks.id", ondelete="SET NULL"), nullable=True)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    
    document_filename = Column(String, nullable=True)
    page_number = Column(Integer, nullable=True)
    
    # Debug
    table_id = Column(String, nullable=True)
    branch_id = Column(String, nullable=True)
    
    vector_score = Column(Float, nullable=True)
    reranker_score = Column(Float, nullable=True)
    retrieval_rank = Column(Integer, nullable=True)
    
    is_final_selected = Column(Boolean, default=False)
    
    query_log = relationship("QueryLog", back_populates="retrievals")
