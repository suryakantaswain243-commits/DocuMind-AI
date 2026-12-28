"""
Build or fetch onnx-e5/model_int8emb.onnx for production deployment.

Resolution order:
1. Reuse existing onnx-e5/model_int8emb.onnx if already present.
2. Download directly from ONNX_MODEL_URL if provided.
3. Download official FP32 intfloat/multilingual-e5-small ONNX weights from
   Hugging Face and apply per-row symmetric INT8 compression on the
   word_embeddings table (366 MB -> 92 MB, total model ~174 MB,
   keeping all 12 transformer layers in FP32 for near-lossless accuracy).
"""

import os
import sys
import tempfile
import urllib.request
from pathlib import Path

DEFAULT_HF_ONNX_URL = (
    "https://huggingface.co/intfloat/multilingual-e5-small/"
    "resolve/main/onnx/model.onnx"
)
TARGET_PATH = Path("onnx-e5/model_int8emb.onnx")
MIN_EXPECTED_BYTES = 50 * 1024 * 1024
USER_AGENT = "DocuMind-AI-DockerBuild/1.0"


def download_file(url: str, destination: Path) -> None:
    print(f"Downloading from {url} ...")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT},
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    next_report = 50 * 1024 * 1024

    with urllib.request.urlopen(request, timeout=300) as response:
        with open(destination, "wb") as out_file:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out_file.write(chunk)
                total += len(chunk)
                if total >= next_report:
                    print(f"  downloaded {total / 1048576:.1f} MB ...")
                    next_report += 50 * 1024 * 1024

    print(f"Download complete: {total / 1048576:.2f} MB")


def compress_word_embeddings_int8(src_path: Path, dst_path: Path) -> None:
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    print("Loading FP32 ONNX graph for per-row INT8 embedding compression...")
    model = onnx.load(str(src_path))

    emb_index = None
    emb_name = None
    for idx, init in enumerate(model.graph.initializer):
        if init.name.endswith("embeddings.word_embeddings.weight"):
            emb_index = idx
            emb_name = init.name
            break

    # Fallback: locate the 250k x 384 word embedding matrix by shape.
    if emb_index is None:
        for idx, init in enumerate(model.graph.initializer):
            dims = list(init.dims)
            if len(dims) == 2 and dims[0] >= 250000 and dims[1] == 384:
                emb_index = idx
                emb_name = init.name
                break

    if emb_index is None or emb_name is None:
        raise RuntimeError(
            "Could not find word embeddings initializer (name or shape)."
        )

    gather_idx = None
    gather_node = None
    for idx, node in enumerate(model.graph.node):
        if node.op_type == "Gather" and emb_name in node.input:
            gather_idx = idx
            gather_node = node
            break

    if gather_idx is None or gather_node is None:
        raise RuntimeError(
            f"Could not find Gather node consuming {emb_name}."
        )

    print(f"Compressing {emb_name} (per-row symmetric INT8)...")
    weights = numpy_helper.to_array(
        model.graph.initializer[emb_index]
    ).astype(np.float32)

    max_abs = np.max(np.abs(weights), axis=1, keepdims=True)
    scales = np.where(max_abs == 0, 1.0, max_abs / 127.0).astype(np.float16)
    quantized = np.clip(
        np.round(weights / scales.astype(np.float32)),
        -127,
        127,
    ).astype(np.int8)

    scale_name = f"{emb_name}_row_scales"
    model.graph.initializer[emb_index].CopyFrom(
        numpy_helper.from_array(quantized, name=emb_name)
    )
    model.graph.initializer.append(
        numpy_helper.from_array(scales, name=scale_name)
    )

    indices_input = gather_node.input[1]
    original_output = gather_node.output[0]
    q_out = f"{original_output}_int8"
    q_fp32_out = f"{original_output}_deq_lhs"
    s_fp16_out = f"{original_output}_scale_fp16"
    s_fp32_out = f"{original_output}_scale_fp32"

    gather_node.output[0] = q_out

    dequant_nodes = [
        helper.make_node(
            "Cast",
            [q_out],
            [q_fp32_out],
            to=TensorProto.FLOAT,
            name="wemb_q_to_fp32",
        ),
        helper.make_node(
            "Gather",
            [scale_name, indices_input],
            [s_fp16_out],
            axis=0,
            name="wemb_gather_scales",
        ),
        helper.make_node(
            "Cast",
            [s_fp16_out],
            [s_fp32_out],
            to=TensorProto.FLOAT,
            name="wemb_scale_to_fp32",
        ),
        helper.make_node(
            "Mul",
            [q_fp32_out, s_fp32_out],
            [original_output],
            name="wemb_dequant_mul",
        ),
    ]

    for offset, node in enumerate(dequant_nodes, start=1):
        model.graph.node.insert(gather_idx + offset, node)

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(dst_path))
    print(f"Saved compressed model: {dst_path} ({dst_path.stat().st_size / 1048576:.2f} MB)")


def main() -> None:
    if TARGET_PATH.exists():
        size = TARGET_PATH.stat().st_size
        print(f"Using existing {TARGET_PATH} ({size / 1048576:.2f} MB)")
        if size < MIN_EXPECTED_BYTES:
            raise RuntimeError(f"Existing model file is too small: {size} bytes")
        return

    custom_url = os.environ.get("ONNX_MODEL_URL", "").strip()
    if custom_url:
        download_file(custom_url, TARGET_PATH)
    else:
        source_url = os.environ.get("HF_ONNX_MODEL_URL", DEFAULT_HF_ONNX_URL).strip()
        with tempfile.TemporaryDirectory(prefix="e5_build_") as temp_dir:
            raw_path = Path(temp_dir) / "model_fp32.onnx"
            download_file(source_url, raw_path)
            compress_word_embeddings_int8(raw_path, TARGET_PATH)

    final_size = TARGET_PATH.stat().st_size
    if final_size < MIN_EXPECTED_BYTES:
        TARGET_PATH.unlink(missing_ok=True)
        print(
            f"ERROR: Downloaded/built model is unexpectedly small: {final_size} bytes",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Model ready: {TARGET_PATH} ({final_size / 1048576:.2f} MB)")


if __name__ == "__main__":
    main()
