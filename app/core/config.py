import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


class SettingsError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    similarity_threshold: float
    top_k: int
    chunk_size: int
    chunk_overlap: int
    llm_model: str
    max_question_length: int
    chroma_path: str
    collection_name: str


def load_settings(require_api_key: bool = True) -> Settings:
    """Read configuration from the environment. Never logs the API key."""
    raw_key = os.environ.get("GROQ_API_KEY")
    api_key = raw_key.strip() if isinstance(raw_key, str) else ""
    if require_api_key and not api_key:
        raise SettingsError("GROQ_API_KEY is required")

    try:
        threshold = float(os.environ.get("SIMILARITY_THRESHOLD", "0.4"))
        top_k = int(os.environ.get("TOP_K", "4"))
        chunk_size = int(os.environ.get("CHUNK_SIZE", "500"))
        chunk_overlap = int(os.environ.get("CHUNK_OVERLAP", "100"))
        max_question_length = int(os.environ.get("MAX_QUESTION_LENGTH", "1000"))
    except ValueError as exc:
        raise SettingsError("Invalid numeric setting") from exc

    if top_k < 1 or chunk_size < 1 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise SettingsError("Invalid chunk or retrieval settings")
    if max_question_length < 1:
        raise SettingsError("Invalid MAX_QUESTION_LENGTH")

    return Settings(
        groq_api_key=api_key,
        similarity_threshold=threshold,
        top_k=top_k,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        llm_model=os.environ.get("LLM_MODEL", "openai/gpt-oss-20b"),
        max_question_length=max_question_length,
        chroma_path=os.environ.get("CHROMA_PATH", "storage/chroma"),
        collection_name=os.environ.get("COLLECTION_NAME", "policies"),
    )
