"""
RAG Service — ChromaDB vector storage with sentence-transformer embeddings.
Enables semantic search across past meeting transcripts.

v3.0 Changes:
  - Sentence-aware chunking with overlap for better retrieval
  - Deduplication via delete-before-add (supports re-indexing)
  - Extended metadata (domain, timestamp) for filtered queries
"""

import re
import math
from datetime import datetime, timezone
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("rag")
# ─── ChromaDB Initialization (Lazy & Optional) ─────────────

_chroma_client = None
_collection = None


def _get_collection():
    """Lazy initialize ChromaDB collection if chromadb package is available."""
    global _chroma_client, _collection
    if _collection is not None:
        return _collection

    try:
        import chromadb
        _chroma_client = chromadb.PersistentClient(path=settings.VECTOR_DB_PATH)
        _collection = _chroma_client.get_or_create_collection(name="transcripts")
        logger.info("ChromaDB vector database initialized successfully.")
        return _collection
    except Exception as e:
        logger.info(f"ChromaDB not initialized ({e}). Using in-memory & database search fallbacks.")
        return None


# ─── Sentence-Aware Text Chunking ────────────────────────────

def chunk_text(text: str, max_words: int = 150, overlap_words: int = 30) -> list:
    """Split text into sentence-aware chunks with overlap for better retrieval.

    Args:
        text: The full transcript text
        max_words: Maximum words per chunk
        overlap_words: Number of words to overlap between chunks for context continuity

    Returns:
        List of text chunks
    """
    if not text or not text.strip():
        return []

    # Split on sentence boundaries
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())

    chunks = []
    current = []
    current_len = 0

    for sent in sentences:
        words = sent.split()
        word_count = len(words)

        if current_len + word_count > max_words and current:
            # Flush current chunk
            chunks.append(" ".join(current))

            # Keep overlap for context continuity
            if len(current) > overlap_words:
                overlap = current[-overlap_words:]
            else:
                overlap = current[-3:] if len(current) >= 3 else current[:]

            current = overlap + words
            current_len = len(current)
        else:
            current.extend(words)
            current_len += word_count

    # Final chunk
    if current:
        chunks.append(" ".join(current))

    return chunks


# ─── Indexing ────────────────────────────────────────────────

def index_transcript(job_id: str, transcript: str, domain: str = None, user_id: str = None):
    """Index a transcript into ChromaDB for future RAG retrieval (tenant-scoped)."""
    collection = _get_collection()
    if not collection:
        return

    chunks = chunk_text(transcript)
    if not chunks:
        return

    try:
        existing = collection.get(where={"job_id": job_id})
        if existing and existing["ids"]:
            collection.delete(ids=existing["ids"])
            logger.info(f"Deleted {len(existing['ids'])} old chunks for job {job_id}")
    except Exception as e:
        logger.warning(f"Could not check for existing chunks: {e}")

    ids = [f"{job_id}_{i}" for i in range(len(chunks))]
    now_iso = datetime.now(timezone.utc).isoformat()
    metadatas = []
    for i, chunk in enumerate(chunks):
        meta = {
            "job_id": job_id,
            "chunk_index": i,
            "domain": domain or "unknown",
            "indexed_at": now_iso,
            "word_count": len(chunk.split()),
        }
        if user_id:
            meta["user_id"] = user_id
        metadatas.append(meta)

    collection.add(
        documents=chunks,
        metadatas=metadatas,
        ids=ids
    )
    logger.info(f"Indexed {len(chunks)} chunks for job {job_id}")


def delete_job_vectors(job_id: str):
    """Delete all vector chunks belonging to a job (Right-to-Be-Forgotten)."""
    collection = _get_collection()
    if not collection:
        return
    try:
        existing = collection.get(where={"job_id": job_id})
        if existing and existing.get("ids"):
            collection.delete(ids=existing["ids"])
            logger.info(f"Deleted {len(existing['ids'])} vector chunks for job {job_id}")
    except Exception as e:
        logger.warning(f"Failed to delete vector chunks for job {job_id}: {e}")


def check_vector_db_health() -> dict:
    """Report ChromaDB status for the /health endpoint."""
    collection = _get_collection()
    if collection is None:
        return {"status": "unavailable", "backend": "chromadb"}
    try:
        return {"status": "healthy", "backend": "chromadb", "chunks": collection.count()}
    except Exception as e:
        return {"status": f"error: {e}", "backend": "chromadb"}


def ensure_user_hydrated(db, user_id: str):
    """Re-index a user's completed transcripts from PostgreSQL if ChromaDB is empty after restart."""
    if db is None or not user_id:
        return
    collection = _get_collection()
    if not collection:
        return
    try:
        existing = collection.get(where={"user_id": user_id}, limit=1)
        if existing and existing.get("ids"):
            return
        from models.database import JobRecord
        jobs = (
            db.query(JobRecord)
            .filter(
                JobRecord.user_id == user_id,
                JobRecord.status == "completed",
                JobRecord.transcript.isnot(None),
            )
            .all()
        )
        for job in jobs:
            index_transcript(job.job_id, job.transcript, domain=job.domain, user_id=user_id)
        if jobs:
            logger.info(f"Hydrated {len(jobs)} meeting(s) into ChromaDB for user {user_id}")
    except Exception as e:
        logger.warning(f"ChromaDB hydration failed (non-fatal): {e}")


# ─── RAG Context Retrieval ───────────────────────────────────

def query_context(transcript: str, n_results: int = 3, user_id: str = None, db=None) -> list:
    """Query ChromaDB for relevant context from the same user's previous transcripts."""
    if not user_id:
        return []
    if db is not None:
        ensure_user_hydrated(db, user_id)
    collection = _get_collection()
    if not collection:
        return []
    try:
        if collection.count() == 0:
            return []

        results = collection.query(
            query_texts=[transcript],
            n_results=min(n_results, collection.count()),
            where={"user_id": user_id},
        )
        if results and results.get("documents") and results["documents"][0]:
            logger.info(f"Retrieved {len(results['documents'][0])} context chunks")
            return results["documents"][0]
        return []
    except Exception as e:
        logger.error(f"RAG query error: {e}")
        return []


# ─── Semantic Meeting Search ─────────────────────────────────

def search_meetings(query: str, n_results: int = 5, domain_filter: str = None, user_id: str = None, db=None) -> list:
    """Search past meeting transcripts semantically (tenant-scoped when user_id is provided)."""
    if db is not None and user_id:
        ensure_user_hydrated(db, user_id)
    collection = _get_collection()
    if not collection:
        return []

    try:
        if collection.count() == 0:
            return []

        query_kwargs = {
            "query_texts": [query],
            "n_results": min(n_results, collection.count()),
            "include": ["documents", "metadatas", "distances"],
        }

        # Tenant + optional domain filtering
        if user_id and domain_filter:
            query_kwargs["where"] = {"$and": [{"user_id": user_id}, {"domain": domain_filter}]}
        elif user_id:
            query_kwargs["where"] = {"user_id": user_id}
        elif domain_filter:
            query_kwargs["where"] = {"domain": domain_filter}

        results = collection.query(**query_kwargs)

        matches = []
        if results and results.get("documents") and results["documents"][0]:
            documents = results["documents"][0]
            metadatas = results["metadatas"][0] if results.get("metadatas") else [{}] * len(documents)
            distances = results["distances"][0] if results.get("distances") else [0.0] * len(documents)

            for doc, meta, dist in zip(documents, metadatas, distances):
                # Convert L2 distance to similarity score
                similarity = math.exp(-dist / 10)
                matches.append({
                    "snippet": doc,
                    "job_id": meta.get("job_id", ""),
                    "chunk_index": meta.get("chunk_index", 0),
                    "domain": meta.get("domain", "unknown"),
                    "relevance_score": round(similarity, 4),
                })

        logger.info(f"Search returned {len(matches)} results for query: '{query[:50]}...'")
        return matches

    except Exception as e:
        logger.error(f"Meeting search error: {e}")
        return []
