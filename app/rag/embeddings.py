_model = None


def get_model():
    """Return the process-wide embedding model, constructing it once."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def embed(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors = get_model().encode(list(texts))
    return [vector.tolist() for vector in vectors]
