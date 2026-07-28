import sys
import os
sys.path.append(os.getcwd())

from database.connection import SessionLocal
from database.crud import list_jobs
from services.rag_service import index_transcript, collection
from models.database import JobRecord

def migrate_and_index():
    print("🚀 VoiceIntel: Synchronizing Neural History and RAG...")
    db = SessionLocal()
    try:
        jobs = list_jobs(db, limit=1000)
        print(f"Checking {len(jobs)} jobs...")
        
        indexed_count = 0
        title_count = 0
        
        # In Chroma, we'll check if already indexed by job_id
        # For simplicity, we'll just try to index all that have transcripts
        for job in jobs:
            if not job.transcript:
                continue
            
            # 1. Update Title if missing (Optional logic)
            if not job.title and job.transcript:
                # Use first few words or something more intelligent
                preview = " ".join(job.transcript.split()[:4]).title()
                if preview:
                    job.title = preview + "..."
                    title_count += 1
            
            # 2. Index into ChromaDB
            # (Note: index_transcript uses collection.add which is okay with duplicates if we manage IDs, 
            # but search_service handles uniqueness via ID. Chroma handles 'add' gracefully or we could upsert)
            try:
                # We chunk it and index it
                index_transcript(job.job_id, job.transcript)
                indexed_count += 1
            except Exception as e:
                print(f"Error indexing {job.job_id}: {e}")
        
        db.commit()
        print(f"✅ Migration Complete!")
        print(f" - Indexed: {indexed_count} jobs")
        print(f" - Titled: {title_count} jobs")
        
    finally:
        db.close()

if __name__ == "__main__":
    migrate_and_index()
