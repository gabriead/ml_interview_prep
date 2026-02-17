from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _split_paths(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _default_chat_fallback_models() -> list[str]:
    return _split_paths(
        os.getenv(
            "OLLAMA_CHAT_FALLBACK_MODELS",
            "phi3.5:latest,qwen2.5-coder:32b,qwen3-coder:latest",
        )
    )


def _default_curriculum_files() -> list[str]:
    return _split_paths(
        os.getenv(
            "CURRICULUM_FILES",
            ",".join(
                [ "/Users/gabriead/Desktop/rand/summaries/Summary_ML_Interview.pdf",
                  "/Users/gabriead/Desktop/rand/summaries/Loss and optimizers.pdf",
                  "/Users/gabriead/Desktop/rand/summaries/Advanced RAG & Applied Evaluation Guide.md",
                  "/Users/gabriead/Desktop/rand/summaries/Async.pdf",
                  "/Users/gabriead/Desktop/rand/summaries/Missing Topics to Add (High-Priority Int.pdf"
                    #"/Users/gabriead/Desktop/obsidian/ML Interview Preparation_DeepSeek.md",
                    #"/Users/gabriead/Desktop/obsidian/ML Interview Preparation_Gemini.md",
                    #"/Users/gabriead/Desktop/obsidian/ML Interview Preparation_GPT.md",
                ]
            ),
        )
    )


@dataclass(frozen=True)
class Settings:
    base_dir: Path = Path(__file__).resolve().parents[2]
    database_path: Path = Path(
        os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parents[1] / "ml_tutor.db"))
    )
    chroma_persist_dir: Path = Path(
        os.getenv("CHROMA_PERSIST_DIR", str(Path(__file__).resolve().parents[1] / "chroma_db"))
    )
    chroma_collection: str = os.getenv("CHROMA_COLLECTION", "ml_interview_curriculum")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    chat_model: str = os.getenv("OLLAMA_CHAT_MODEL", "deepseek-r1:70b")
    grading_model: str = os.getenv("OLLAMA_GRADING_MODEL", "phi3.5:latest")
    chat_fallback_models: list[str] = field(default_factory=_default_chat_fallback_models)
    embedding_model: str = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
    retrieval_k: int = int(os.getenv("RAG_TOP_K", "6"))
    curriculum_files: list[str] = field(default_factory=_default_curriculum_files)


settings = Settings()
