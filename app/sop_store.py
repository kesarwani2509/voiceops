"""SOP knowledge base.

Each SOP markdown file is split into chunks at every '## ' heading.
Chunks are stored in an in-memory ChromaDB collection and searched by meaning.
The collection is rebuilt at startup, so there is nothing to persist or migrate.
"""

import logging

import chromadb

from app.config import settings

log = logging.getLogger(__name__)
_collection = None


def _sections(text: str) -> list[tuple[str, str]]:
    """Split one markdown file into (heading, body) pairs at each '## ' heading."""
    sections, heading, body = [], "Overview", []
    for line in text.splitlines()[1:]:  # line 0 is the '# ' title
        if line.startswith("## "):
            sections.append((heading, "\n".join(body).strip()))
            heading, body = line[3:].strip(), []
        else:
            body.append(line)
    sections.append((heading, "\n".join(body).strip()))
    return [(h, b) for h, b in sections if b]


def _load_chunks() -> list[dict]:
    chunks = []
    for path in sorted((settings.seed_dir / "sops").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = text.splitlines()[0].lstrip("# ").strip()
        for i, (heading, body) in enumerate(_sections(text)):
            chunks.append(
                {"id": f"{path.stem}#{i}", "section": f"{title} / {heading}", "text": body}
            )
    return chunks


def get_collection():
    global _collection
    if _collection is None:
        client = chromadb.EphemeralClient()
        collection = client.get_or_create_collection("sops")
        chunks = _load_chunks()
        collection.upsert(
            ids=[c["id"] for c in chunks],
            documents=[f"{c['section']}\n{c['text']}" for c in chunks],
            metadatas=[{"section": c["section"]} for c in chunks],
        )
        _collection = collection
    return _collection


def search(query: str, k: int = 3) -> list[dict]:
    """Return the k most relevant SOP chunks. Never raises: returns [] if search fails."""
    try:
        collection = get_collection()
        result = collection.query(query_texts=[query], n_results=min(k, collection.count()))
    except Exception:  # the policy rules still work without retrieval
        log.exception("SOP search failed")
        return []
    return [
        {"chunk_id": cid, "section": meta["section"], "text": doc}
        for cid, doc, meta in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], strict=True
        )
    ]


def warm_up() -> None:
    """Build the index once (also downloads the embedding model). Used in the Dockerfile."""
    get_collection()
    search("warranty SLA")
