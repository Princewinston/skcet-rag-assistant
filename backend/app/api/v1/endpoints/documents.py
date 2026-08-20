from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import BaseModel
import os
import uuid
import hashlib

from app.database.connection import get_db
from app.database.models import Document, DocumentChunk
from app.ingestion.parser import DocumentParser
from app.chunking.splitter import SemanticChunker
from app.embeddings.service import EmbeddingService

router = APIRouter()

@router.get("")
async def get_documents(db: AsyncSession = Depends(get_db)):
    # Query all documents with their chunk count
    query = select(Document.id, Document.filename, Document.status, Document.uploaded_at, Document.file_hash,
                   func.count(DocumentChunk.id).label("chunk_count")) \
            .outerjoin(DocumentChunk, Document.id == DocumentChunk.document_id) \
            .group_by(Document.id) \
            .order_by(Document.uploaded_at.desc())
            
    result = await db.execute(query)
    
    docs = []
    for row in result:
        docs.append({
            "id": str(row.id),
            "filename": row.filename,
            "status": row.status,
            "uploaded_at": row.uploaded_at.isoformat() if row.uploaded_at else None,
            "chunk_count": row.chunk_count
        })
    return docs

from app.api.v1.auth import verify_admin_key

@router.delete("/{document_id}")
async def delete_document(
    document_id: str, 
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(verify_admin_key)
):
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid document ID format")

    doc = await db.get(Document, doc_uuid)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found in database")
        
    filename = doc.filename
    safe_filename = os.path.basename(filename)
    file_path = os.path.join("app", "documents", safe_filename)
    
    # Delete from database (this will cascade to chunks)
    await db.delete(doc)
    await db.commit()
    
    # Delete physical file
    if os.path.exists(file_path):
        os.remove(file_path)
        
    return {"message": "Document deleted successfully"}

@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    display_name: str = Form(None),
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(verify_admin_key)
):
    if not file.filename.endswith((".pdf", ".docx")):
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported.")
        
    file_bytes = await file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    
    # Check if hash already exists
    existing = await db.execute(select(Document).where(Document.file_hash == file_hash))
    if existing.scalars().first():
        raise HTTPException(status_code=409, detail="Document already exists in the knowledge base.")
    
    final_filename = display_name if display_name else file.filename
    # Ensure it keeps extension
    if display_name and not final_filename.lower().endswith(('.pdf', '.docx')):
        ext = os.path.splitext(file.filename)[1]
        final_filename += ext
        
    safe_filename = os.path.basename(final_filename)
    
    # Save file to disk
    os.makedirs(os.path.join("app", "documents"), exist_ok=True)
    file_path = os.path.join("app", "documents", safe_filename)
    
    # If a file with same name exists, it might be overwritten. 
    # For safety, we could prepend UUID, but keeping original name for UI simplicity.
    with open(file_path, "wb") as f:
        f.write(file_bytes)
    
    # Create DB entry
    doc = Document(
        filename=final_filename,
        file_hash=file_hash,
        status="PROCESSING"
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    
    # Process in background
    background_tasks.add_task(process_document, doc.id, final_filename, file_bytes, db)
    
    return {"message": "Document uploaded and processing started.", "document_id": str(doc.id)}

async def process_document(doc_id, filename, file_bytes: bytes, db: AsyncSession):
    try:
        # 1. Parse
        parser = DocumentParser()
        if filename.endswith(".pdf"):
            pages = parser.parse_pdf(file_bytes)
        else:
            pages = parser.parse_docx(file_bytes)
            
        # 2. Chunk
        chunker = SemanticChunker()
        chunks = []
        for page in pages:
            if page.get("text"):
                page_chunks = chunker.chunk_text(page["text"])
                for text_chunk in page_chunks:
                    chunks.append({
                        "page_number": page["page_number"],
                        "text": text_chunk,
                        "metadata": {}
                    })
            for tbl in page.get("tables", []):
                tbl_chunks = chunker.chunk_text(tbl["text"])
                for text_chunk in tbl_chunks:
                    enhanced_text = f"{text_chunk.strip()}\nSource: {filename}\nPage: {page['page_number']}"
                    chunks.append({
                        "page_number": page["page_number"],
                        "text": enhanced_text,
                        "metadata": {"table_id": tbl["table_id"]}
                    })
                
        # 3. Embed
        texts_to_embed = [c["text"] for c in chunks]
        embeddings = EmbeddingService.embed_documents(texts_to_embed)
        
        # 4. Save to DB
        db_chunks = []
        for i, chunk in enumerate(chunks):
            db_chunk = DocumentChunk(
                document_id=doc_id,
                page_number=chunk["page_number"],
                text_content=chunk["text"],
                embedding=embeddings[i],
                metadata_=chunk["metadata"]
            )
            db_chunks.append(db_chunk)
            
        db.add_all(db_chunks)
        
        # Update status
        doc = await db.get(Document, doc_id)
        doc.status = "COMPLETED"
        await db.commit()
        
    except Exception as e:
        doc = await db.get(Document, doc_id)
        doc.status = "FAILED"
        await db.commit()
        import logging
        logging.error(f"Failed to process document {doc_id}: {e}")

@router.get("/{document_id}/file")
async def get_document_file(document_id: str, db: AsyncSession = Depends(get_db)):
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid document ID format")

    doc = await db.get(Document, doc_uuid)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found in database")
        
    filename = doc.filename
    safe_filename = os.path.basename(filename)
    file_path = os.path.join("app", "documents", safe_filename)
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File not found on disk: {safe_filename}")
        
    media_type = "application/pdf" if safe_filename.lower().endswith('.pdf') else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    
    return FileResponse(file_path, media_type=media_type, filename=safe_filename)
