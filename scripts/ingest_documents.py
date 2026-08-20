import os
import sys
import hashlib
import asyncio
from pathlib import Path

# Add backend directory to path
sys.path.append(str(Path(__file__).parent.parent / "backend"))

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.database.connection import AsyncSessionLocal
from app.database.models import Document, DocumentChunk
from app.ingestion.parser import DocumentParser
from app.chunking.splitter import SemanticChunker
from app.embeddings.service import EmbeddingService

async def get_file_hash(filepath: Path) -> str:
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

async def process_document(db: AsyncSession, filepath: Path, chunker: SemanticChunker) -> dict:
    result = {
        "status": "failed",
        "reason": "",
        "chunks": 0,
        "embeddings": 0,
        "pages": 0
    }
    
    if filepath.suffix.lower() != '.pdf':
        result["reason"] = f"Unsupported file extension: {filepath.suffix}"
        return result
        
    try:
        # Check size (e.g., max 50MB)
        if filepath.stat().st_size > 50 * 1024 * 1024:
            result["reason"] = "File too large (>50MB)"
            return result

        file_hash = await get_file_hash(filepath)
        
        # Idempotency check
        stmt = select(Document).where(Document.file_hash == file_hash)
        existing = (await db.execute(stmt)).scalar_one_or_none()
        if existing:
            result["status"] = "skipped"
            result["reason"] = "Duplicate file hash already exists"
            return result

        # Read bytes and parse
        with open(filepath, "rb") as f:
            file_bytes = f.read()
            
        pages = DocumentParser.parse_pdf(file_bytes)
        result["pages"] = len(pages)
        
        if not pages:
            result["reason"] = "No text could be extracted (even with OCR)"
            return result

        # Create Document record
        doc = Document(
            filename=filepath.name,
            file_hash=file_hash,
            document_type="college_pdf",
            status="PROCESSING"
        )
        db.add(doc)
        await db.flush() # To get doc.id

        total_chunks_created = 0
        total_embeddings = 0

        # Chunk and Embed
        for page in pages:
            page_num = page["page_number"]
            page_text = page["text"]
            
            chunks = chunker.chunk_text(page_text)
            
            for chunk_text in chunks:
                if not chunk_text.strip():
                    continue
                    
                # Generate embedding
                embedding = EmbeddingService.embed_text(chunk_text)
                total_embeddings += 1
                
                # Save chunk
                doc_chunk = DocumentChunk(
                    document_id=doc.id,
                    page_number=page_num,
                    text_content=chunk_text,
                    embedding=embedding
                )
                db.add(doc_chunk)
                total_chunks_created += 1

        doc.status = "COMPLETED"
        await db.commit()

        result["status"] = "success"
        result["chunks"] = total_chunks_created
        result["embeddings"] = total_embeddings
        
    except Exception as e:
        await db.rollback()
        result["reason"] = str(e)
        
    return result

async def main():
    target_dir = Path(__file__).parent.parent / "backend" / "app" / "documents"
    
    if not target_dir.exists():
        print(f"Error: Target directory does not exist: {target_dir}")
        return
        
    print(f"Scanning directory: {target_dir}")
    pdf_files = list(target_dir.rglob("*.pdf"))
    
    if not pdf_files:
        print("No PDF files found.")
        return

    print(f"Discovered {len(pdf_files)} PDF files.")
    
    chunker = SemanticChunker(max_chunk_size=1000)
    
    metrics = {
        "discovered": len(pdf_files),
        "success": 0,
        "failed": 0,
        "skipped": 0,
        "pages": 0,
        "chunks": 0,
        "embeddings": 0
    }
    
    failed_files = []
    
    # Process sequentially to avoid memory overload with large PDFs
    async with AsyncSessionLocal() as db:
        for idx, filepath in enumerate(pdf_files, 1):
            print(f"[{idx}/{len(pdf_files)}] Processing {filepath.name}...", end=" ", flush=True)
            
            res = await process_document(db, filepath, chunker)
            
            if res["status"] == "success":
                metrics["success"] += 1
                metrics["pages"] += res["pages"]
                metrics["chunks"] += res["chunks"]
                metrics["embeddings"] += res["embeddings"]
                print(f"SUCCESS ({res['pages']} pages, {res['chunks']} chunks)")
            elif res["status"] == "skipped":
                metrics["skipped"] += 1
                print("SKIPPED (Duplicate)")
            else:
                metrics["failed"] += 1
                failed_files.append((filepath.name, res["reason"]))
                print(f"FAILED - {res['reason']}")
                
    # Summary
    print("\n" + "="*40)
    print("INGESTION SUMMARY")
    print("="*40)
    print(f"Documents discovered: {metrics['discovered']}")
    print(f"Successfully processed: {metrics['success']}")
    print(f"Documents skipped as duplicates: {metrics['skipped']}")
    print(f"Failed: {metrics['failed']}")
    print(f"Pages processed: {metrics['pages']}")
    print(f"Chunks created: {metrics['chunks']}")
    print(f"Embeddings created: {metrics['embeddings']}")
    print("="*40)
    
    if failed_files:
        print("\nFailed Files:")
        for name, reason in failed_files:
            print(f"- {name}: {reason}")

if __name__ == "__main__":
    asyncio.run(main())
