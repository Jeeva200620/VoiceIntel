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
import chromadb
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("rag")

# ─── Embedding Function ──────────────────────────────────────

_embedding_fn = None


def _get_embedding_function():
    """Lazy-load sentence-transformer embedding function for ChromaDB."""
    global _embedding_fn
    if _embedding_fn is not None:
        return _embedding_fn

    try:
        from chromadb.utils import embedding_functions
        _embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=settings.EMBEDDING_MODEL,
        )
        logger.info(f"Loaded sentence-transformer embedding model: {settings.EMBEDDING_MODEL}")
        return _embedding_fn
    except Exception as e:
        logger.warning(f"Failed to load sentence-transformer ({e}). Using ChromaDB default embeddings.")
        return None


# ─── ChromaDB Initialization ────────────────────────────────

try:
    chroma_client = chromadb.PersistentClient(path=settings.VECTOR_DB_PATH)
    ef = _get_embedding_function()

    collection_kwargs = {"name": "transcripts"}
    if ef is not None:
        collection_kwargs["embedding_function"] = ef

    collection = chroma_client.get_or_create_collection(**collection_kwargs)
    logger.info("ChromaDB initialized successfully.")
except Exception as e:
    logger.error(f"Error initializing ChromaDB: {e}")
    collection = None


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

def index_transcript(job_id: str, transcript: str, domain: str = None):
    """Index a transcript into ChromaDB for future RAG retrieval.

    Supports re-indexing: deletes old chunks for this job_id before adding new ones.
    """
    if not collection:
        return

    chunks = chunk_text(transcript)
    if not chunks:
        return

    # Delete previous chunks for this job (deduplication / re-index support)
    try:
        existing = collection.get(where={"job_id": job_id})
        if existing and existing["ids"]:
            collection.delete(ids=existing["ids"])
            logger.info(f"Deleted {len(existing['ids'])} old chunks for job {job_id}")
    except Exception as e:
        logger.warning(f"Could not check for existing chunks: {e}")

    # Build IDs and metadata
    ids = [f"{job_id}_{i}" for i in range(len(chunks))]
    now_iso = datetime.now(timezone.utc).isoformat()
    metadatas = [
        {
            "job_id": job_id,
            "chunk_index": i,
            "domain": domain or "unknown",
            "indexed_at": now_iso,
            "word_count": len(chunk.split()),
        }
        for i, chunk in enumerate(chunks)
    ]

    collection.add(
        documents=chunks,
        metadatas=metadatas,
        ids=ids
    )
    logger.info(f"Indexed {len(chunks)} chunks for job {job_id}")


# ─── RAG Context Retrieval ───────────────────────────────────

def query_context(transcript: str, n_results: int = 3) -> list:
    """Query ChromaDB for relevant context from previous transcripts."""
    if not collection:
        return []
    try:
        if collection.count() == 0:
            return []

        results = collection.query(
            query_texts=[transcript],
            n_results=min(n_results, collection.count())
        )
        if results and results.get("documents") and results["documents"][0]:
            logger.info(f"Retrieved {len(results['documents'][0])} context chunks")
            return results["documents"][0]
        return []
    except Exception as e:
        logger.error(f"RAG query error: {e}")
        return []


# ─── Semantic Meeting Search ─────────────────────────────────

def search_meetings(query: str, n_results: int = 5, domain_filter: str = None) -> list:
    """Search past meeting transcripts semantically.

    Args:
        query: Natural language search query
        n_results: Maximum number of results to return
        domain_filter: Optional domain to filter by (e.g., "Meeting", "Lecture")

    Returns:
        List of matching segments with metadata and relevance scores.
    """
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

        # Optional domain filtering
        if domain_filter:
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
