
import gc
import logging
import threading
from pathlib import Path


# =====================================================
# CONFIGURATION
# =====================================================

EMBEDDING_DIMENSION = 384
BATCH_SIZE = 2
MAX_SEQUENCE_LENGTH = 256

# XLM-RoBERTa fairseq token IDs used by intfloat/multilingual-e5-small
CLS_TOKEN_ID = 0   # <s>
PAD_TOKEN_ID = 1   # <pad>
EOS_TOKEN_ID = 2   # </s>
UNK_TOKEN_ID = 3   # <unk>

MODEL_DIR = Path(__file__).resolve().parents[2] / "onnx-e5"
QUANTIZED_MODEL_PATH = MODEL_DIR / "model_int8emb.onnx"
DEFAULT_MODEL_PATH = MODEL_DIR / "model.onnx"
SPM_MODEL_PATH = MODEL_DIR / "sentencepiece.bpe.model"

logger = logging.getLogger(__name__)

embedding_model = None
tokenizer = None

# RLock prevents recursive-lock deadlocks during first model loading.
model_lock = threading.RLock()


# =====================================================
# LOAD ONNX MODEL (LAZY SINGLETON)
# =====================================================

def _resolve_model_path() -> Path:
    if QUANTIZED_MODEL_PATH.exists():
        return QUANTIZED_MODEL_PATH
    if DEFAULT_MODEL_PATH.exists():
        return DEFAULT_MODEL_PATH
    raise FileNotFoundError(
        f"ONNX model not found in {MODEL_DIR}. "
        "Expected model_int8emb.onnx or model.onnx."
    )


def get_embedding_model():

    global embedding_model, tokenizer

    if embedding_model is None:

        with model_lock:

            if embedding_model is None:

                model_path = _resolve_model_path()

                if not SPM_MODEL_PATH.exists():
                    raise FileNotFoundError(
                        f"SentencePiece model not found: {SPM_MODEL_PATH}"
                    )

                logger.info(
                    "Loading ONNX E5 embedding model from %s...",
                    model_path.name
                )

                # Lazy imports keep FastAPI startup memory low.
                import onnxruntime as ort
                import sentencepiece as spm

                options = ort.SessionOptions()
                options.intra_op_num_threads = 1
                options.inter_op_num_threads = 1
                options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                options.graph_optimization_level = (
                    ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
                )
                options.enable_cpu_mem_arena = False
                options.enable_mem_pattern = False

                session = ort.InferenceSession(
                    str(model_path),
                    sess_options=options,
                    providers=["CPUExecutionProvider"]
                )

                # Using SentencePiece directly saves ~215 MB RAM compared
                # to loading the 250k-vocab Hugging Face tokenizer.json.
                sp_tokenizer = spm.SentencePieceProcessor(
                    model_file=str(SPM_MODEL_PATH)
                )

                embedding_model = session
                tokenizer = sp_tokenizer
                gc.collect()

                logger.info(
                    "ONNX E5 model (%s) loaded successfully.",
                    model_path.name
                )

    return embedding_model


def unload_embedding_model():
    """
    Temporarily release the ONNX session and tokenizer to free ~250 MB RAM
    before spawning heavy external subprocesses (e.g., LibreOffice) on
    512 MB hosting instances. The next embedding call reloads lazily.
    """
    global embedding_model, tokenizer

    with model_lock:
        if embedding_model is not None or tokenizer is not None:
            logger.info("Unloading ONNX E5 model to free memory...")
            embedding_model = None
            tokenizer = None
            gc.collect()


# =====================================================
# SENTENCEPIECE -> XLM-ROBERTA TOKENIZATION
# =====================================================

def _encode_texts(texts: list[str]):
    import numpy as np

    all_ids = []
    all_masks = []
    max_content_length = MAX_SEQUENCE_LENGTH - 2

    for text in texts:
        raw_ids = tokenizer.encode(text, out_type=int)
        mapped = [
            UNK_TOKEN_ID if token_id == 0
            else CLS_TOKEN_ID if token_id == 1
            else EOS_TOKEN_ID if token_id == 2
            else token_id + 1
            for token_id in raw_ids[:max_content_length]
        ]
        ids = [CLS_TOKEN_ID] + mapped + [EOS_TOKEN_ID]
        all_ids.append(ids)
        all_masks.append([1] * len(ids))

    batch_max = max(len(ids) for ids in all_ids)

    for ids, mask in zip(all_ids, all_masks):
        pad_length = batch_max - len(ids)
        if pad_length > 0:
            ids.extend([PAD_TOKEN_ID] * pad_length)
            mask.extend([0] * pad_length)

    return (
        np.asarray(all_ids, dtype=np.int64),
        np.asarray(all_masks, dtype=np.int64),
    )


# =====================================================
# INTERNAL BATCH ENCODING
# =====================================================

def _encode_batch(texts: list[str]):
    import numpy as np

    model = get_embedding_model()

    input_ids, attention_mask = _encode_texts(texts)

    input_names = {item.name for item in model.get_inputs()}
    output_names = [item.name for item in model.get_outputs()]

    feed = {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
    }
    if "token_type_ids" in input_names:
        feed["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

    if "sentence_embedding" in output_names:
        outputs = model.run(["sentence_embedding"], feed)
        embeddings = np.asarray(outputs[0], dtype=np.float32)
    else:
        target_output = (
            "last_hidden_state"
            if "last_hidden_state" in output_names
            else output_names[0]
        )
        token_embeddings = np.asarray(
            model.run([target_output], feed)[0],
            dtype=np.float32,
        )
        # Masked mean pooling matches SentenceTransformers E5 pooling exactly.
        mask_expanded = attention_mask[:, :, None].astype(np.float32)
        summed = np.sum(token_embeddings * mask_expanded, axis=1)
        counts = np.clip(np.sum(mask_expanded, axis=1), a_min=1e-9, a_max=None)
        embeddings = summed / counts

    expected_shape = (
        len(texts),
        EMBEDDING_DIMENSION
    )

    if embeddings.shape != expected_shape:
        raise ValueError(
            f"Invalid embedding shape: {embeddings.shape}"
        )

    # Normalize embeddings.
    norms = np.linalg.norm(
        embeddings,
        axis=1,
        keepdims=True
    )

    if np.any(norms == 0):
        raise ValueError(
            "Model generated a zero-length embedding."
        )

    embeddings = embeddings / norms

    return embeddings.tolist()


# =====================================================
# GENERATE QUERY EMBEDDING
# =====================================================

def generate_embedding(text: str):

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text cannot be empty.")

    formatted_query = f"query: {text.strip()}"

    with model_lock:

        embeddings = _encode_batch(
            [formatted_query]
        )

    result = embeddings[0]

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

    if any(
        not isinstance(text, str) or not text.strip()
        for text in texts
    ):
        raise ValueError(
            "Document chunks cannot contain empty text."
        )

    results = []

    with model_lock:

        for start in range(0, len(texts), BATCH_SIZE):

            batch_texts = texts[
                start:start + BATCH_SIZE
            ]

            formatted_passages = [
                f"passage: {text.strip()}"
                for text in batch_texts
            ]

            batch_results = _encode_batch(
                formatted_passages
            )

            if len(batch_results) != len(batch_texts):
                raise ValueError(
                    "Embedding count does not match input batch."
                )

            results.extend(batch_results)

    if len(results) != len(texts):
        raise ValueError(
            "Embedding count does not match input text count."
        )

    return results
