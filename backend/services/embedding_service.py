
import logging

from sentence_transformers import SentenceTransformer


# =====================================================
# CONFIGURATION
# =====================================================

MODEL_NAME = "intfloat/multilingual-e5-small"

EMBEDDING_DIMENSION = 384

BATCH_SIZE = 16

logger = logging.getLogger(__name__)

embedding_model = None


# =====================================================
# LOAD MODEL
# =====================================================

def get_embedding_model():

    global embedding_model

    if embedding_model is None:

        logger.info(
            "Loading multilingual E5 embedding model..."
        )

        embedding_model = SentenceTransformer(
            MODEL_NAME,
            device="cpu"
        )

        embedding_model.max_seq_length = 512

        logger.info(
            "Multilingual E5 model loaded successfully."
        )

    return embedding_model


# =====================================================
# GENERATE QUERY EMBEDDING
# =====================================================

def generate_embedding(text: str):

    if not text or not text.strip():
        raise ValueError("Text cannot be empty")

    model = get_embedding_model()

    # E5 requires the query prefix for search queries.
    formatted_query = f"query: {text.strip()}"

    embedding = model.encode(
        formatted_query,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    result = embedding.tolist()

    if len(result) != EMBEDDING_DIMENSION:
        raise ValueError(
            "Invalid embedding dimension. Expected 384."
        )

    return result


# =====================================================
# GENERATE DOCUMENT EMBEDDINGS
# =====================================================

def generate_embeddings(texts: list[str]):

    if not texts:
        return []

    if any(not text or not text.strip() for text in texts):
        raise ValueError(
            "Document chunks cannot contain empty text."
        )

    model = get_embedding_model()

    # E5 requires passage prefixes for stored documents.
    formatted_passages = [
        f"passage: {text.strip()}"
        for text in texts
    ]

    embeddings = model.encode(
        formatted_passages,
        normalize_embeddings=True,
        show_progress_bar=False,
        batch_size=BATCH_SIZE
    )

    results = embeddings.tolist()

    if len(results) != len(texts):
        raise ValueError(
            "Embedding count does not match input text count."
        )

    for embedding in results:

        if len(embedding) != EMBEDDING_DIMENSION:
            raise ValueError(
                "Invalid embedding dimension. Expected 384."
            )

    return results
