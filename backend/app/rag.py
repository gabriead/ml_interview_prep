from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, TypeVar

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from ollama import Client

from .config import settings
from .repository import get_or_create_topic

HEADERS_TO_SPLIT_ON = [
    ("#", "h1"),
    ("##", "h2"),
    ("###", "h3"),
    ("####", "h4"),
]

T = TypeVar("T")


def _topic_from_doc(doc: Document) -> str:
    metadata = doc.metadata or {}
    for key in ("h2", "h1", "h3", "h4"):
        value = metadata.get(key)
        if value:
            return str(value)
    return "General ML"


def _parse_markdown(path: Path) -> list[Document]:
    text = path.read_text(encoding="utf-8")
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=HEADERS_TO_SPLIT_ON,
        strip_headers=False,
    )
    docs = header_splitter.split_text(text)

    chunk_splitter = RecursiveCharacterTextSplitter(
        chunk_size=900,
        chunk_overlap=150,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunked_docs = chunk_splitter.split_documents(docs)

    for idx, doc in enumerate(chunked_docs):
        doc.metadata["source"] = str(path)
        doc.metadata["chunk_id"] = idx
        doc.metadata["topic"] = _topic_from_doc(doc)
    return chunked_docs


def _load_curriculum_documents(curriculum_files: Iterable[str]) -> list[Document]:
    docs: list[Document] = []
    missing: list[str] = []

    for file_path in curriculum_files:
        path = Path(file_path)
        if not path.exists():
            missing.append(str(path))
            continue
        docs.extend(_parse_markdown(path))

    if missing:
        raise FileNotFoundError(
            "The following curriculum files are missing:\n" + "\n".join(missing)
        )
    if not docs:
        raise ValueError("No curriculum documents were parsed.")
    return docs


def _embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url)


def _is_missing_model_error(exc: Exception, model_name: str) -> bool:
    error_text = str(exc).lower()
    return "not found" in error_text and model_name.lower() in error_text


def _pull_embedding_model() -> None:
    client = Client(host=settings.ollama_base_url)
    # Non-streaming pull so this call blocks until the model is available.
    client.pull(model=settings.embedding_model, stream=False)


def _with_embedding_model_ready(operation: Callable[[], T]) -> T:
    try:
        return operation()
    except Exception as exc:
        if _is_missing_model_error(exc, settings.embedding_model):
            _pull_embedding_model()
            return operation()
        raise


def get_vector_store() -> Chroma:
    settings.chroma_persist_dir.mkdir(parents=True, exist_ok=True)
    return Chroma(
        collection_name=settings.chroma_collection,
        persist_directory=str(settings.chroma_persist_dir),
        embedding_function=_embeddings(),
    )


def ingest_curriculum() -> dict[str, int | str]:
    docs = _load_curriculum_documents(settings.curriculum_files)

    def _index_documents() -> None:
        # Recreate collection for deterministic re-indexing.
        vector_store = get_vector_store()
        try:
            vector_store.delete_collection()
        except Exception:
            pass
        vector_store = get_vector_store()
        vector_store.add_documents(docs)

    _with_embedding_model_ready(_index_documents)

    ordered_topics: list[str] = []
    seen_topics: set[str] = set()
    for doc in docs:
        topic_name = str(doc.metadata.get("topic", "General ML"))
        if topic_name not in seen_topics:
            seen_topics.add(topic_name)
            ordered_topics.append(topic_name)

    for topic_name in ordered_topics:
        get_or_create_topic(topic_name)

    return {
        "documents_indexed": len(docs),
        "topics_synced": len(ordered_topics),
        "first_topic": ordered_topics[0] if ordered_topics else "General ML",
    }


def retrieve_ground_truth(query: str, k: int | None = None) -> list[Document]:
    def _search() -> list[Document]:
        vector_store = get_vector_store()
        return vector_store.similarity_search(query, k=k or settings.retrieval_k)

    try:
        return _with_embedding_model_ready(_search)
    except Exception as exc:
        raise RuntimeError(
            "Vector store is not ready. Run /api/ingest after starting the backend, and ensure Ollama is running."
        ) from exc
