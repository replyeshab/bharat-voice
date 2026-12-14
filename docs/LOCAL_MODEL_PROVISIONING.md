# Free local OCR, vision, translation and study models

BharatVoice keeps uploaded documents in Backblaze B2. The ARQ worker downloads each document to memory for processing; it does not use the Render filesystem as permanent document storage. Model archives are also stored in a private B2 bucket and copied to a local cache only for inference.

The OCR, document-summary, study-chat, translation and optional vision routes described here do not call paid hosted AI inference APIs. Public web search is a separate, on-demand metasearch route. Speech recognition, speech synthesis and video dubbing are separate product features and may still use configured hosted providers.

## What runs automatically

- Searchable PDFs use their embedded text layer. Scanned PDFs and raster uploads use local Tesseract with the selected or script-detected language packs.
- Shared writing systems are not treated as language identification. Devanagari is OCRed with the installed Hindi, Marathi and Sanskrit packs together; Bengali-Assamese pages use the Bengali script baseline. The exact language must still be confirmed before translating when it is ambiguous.
- Native PDF tables are extracted locally, added to the searchable page text and shown with their cell structure.
- Formula-like regions can receive a separate Pix2Text MFR-1.5 LaTeX candidate. It is always shown as unverified; it never overwrites the original OCR text.
- Low-confidence English handwriting lines can receive an optional local TrOCR candidate. This current TrOCR adapter is **English-only** and is not a multilingual handwriting solution.
- Embedded images and large vector regions are detected. When a Qwen2.5-VL bundle is configured and the worker has sufficient RAM/VRAM, BharatVoice generates separate, unverified descriptions of those visual regions.
- The extractive study notes are built from source spans. The conceptual tutor uses a separate local GGUF model and a second-pass evidence review. The verifier is a review aid, not a formal proof of correctness.
- IndicTrans2 translates the summary and conceptual explanation into the user's selected output language when the required local model family is present.
- Current/freshness-sensitive questions and explicit web-search requests can trigger public metasearch. Returned result snippets are shown as web citations, separate from document page citations.

## B2 archive contract

Upload each archive to the existing private bucket under a `private/models/` key. The archive must be a gzip-compressed tar file (`.tar.gz`). The SHA-256 in the deployment manifest must match the exact uploaded bytes.

| Manifest name | Required archive contents |
|---|---|
| `indictrans2` | Three top-level directories: `en-indic/`, `indic-en/`, `indic-indic/`. Each contains a complete local Hugging Face snapshot for that model family, including tokenizer/config/weight files. |
| `pix2text` | Top-level `mfr-1.5-onnx/` directory containing the complete MFR-1.5 ONNX model files. |
| `handwriting` | A TrOCR-compatible model snapshot at archive root (for example `config.json`, processor/tokenizer files and model weights). The current adapter uses it only for low-confidence English lines. |
| `local_llm` | Exactly one `.gguf` chat model file anywhere in the archive. Use a quantized model whose chat template is supported by llama.cpp. |
| `local_vision` | A complete local Qwen2.5-VL Hugging Face snapshot at archive root, including the processor, tokenizer, config and model weights. This model is optional and resource-intensive. |

Do not put secrets in these archives. The loader accepts only keys beginning with `private/`, validates the SHA-256, limits compressed and expanded size, rejects symlinks/special files/path traversal, and extracts into a staging directory before making the model cache visible.

Example archive creation commands (run on a trusted machine after downloading the upstream model files):

```bash
# Pix2Text: the archive contains the mfr-1.5-onnx/ directory.
tar -czf pix2text.tar.gz -C /path/to/pix2text-cache mfr-1.5-onnx

# IndicTrans2: the three directories must be at archive root.
tar -czf indictrans2.tar.gz -C /path/to/indictrans2-models en-indic indic-en indic-indic

# TrOCR: files such as config.json must be at archive root.
tar -czf handwriting.tar.gz -C /path/to/trocr-model .

# GGUF: the archive must contain one .gguf model.
tar -czf local-learning.tar.gz -C /path/to/gguf-model model-q4.gguf

# Qwen2.5-VL: the snapshot files must be at archive root.
tar -czf qwen2.5-vl.tar.gz -C /path/to/qwen2.5-vl-snapshot .
sha256sum pix2text.tar.gz indictrans2.tar.gz handwriting.tar.gz local-learning.tar.gz qwen2.5-vl.tar.gz
```

Upload the files to B2, then set `LOCAL_MODEL_ARTIFACTS_JSON` in the backend/worker environment to one minified JSON object. Replace the example keys, hashes and sizes with the real values:

```json
{
  "indictrans2": {"key":"private/models/indictrans2.tar.gz","sha256":"<64-hex-sha256>","max_bytes":3500000000,"max_unpacked_bytes":7000000000},
  "pix2text": {"key":"private/models/pix2text.tar.gz","sha256":"<64-hex-sha256>","max_bytes":1800000000,"max_unpacked_bytes":4000000000},
  "handwriting": {"key":"private/models/handwriting.tar.gz","sha256":"<64-hex-sha256>","max_bytes":1800000000,"max_unpacked_bytes":4000000000},
  "local_llm": {"key":"private/models/local-learning.tar.gz","sha256":"<64-hex-sha256>","max_bytes":2500000000,"max_unpacked_bytes":5000000000},
  "local_vision": {"key":"private/models/qwen2.5-vl.tar.gz","sha256":"<64-hex-sha256>","max_bytes":8000000000,"max_unpacked_bytes":12000000000}
}
```

Only include entries for archives you actually uploaded. A missing archive is treated as an unavailable optional model, not as a reason to send the document to a hosted provider.

## Docker build options

Build both the API and ARQ worker with the same optional extras. The Tesseract base packages are already installed in the Dockerfiles; the following extras add Python inference libraries only:

```bash
# From the backend/ directory:
docker build -f Dockerfile \
  --build-arg INSTALL_MATH_OCR=true \
  --build-arg INSTALL_HANDWRITING_OCR=true \
  --build-arg INSTALL_LOCAL_TRANSLATION=true \
  --build-arg INSTALL_LOCAL_LLM=true \
  --build-arg INSTALL_LOCAL_VISION=true \
  -t bharatvoice-api .

docker build -f worker.Dockerfile \
  --build-arg INSTALL_MATH_OCR=true \
  --build-arg INSTALL_HANDWRITING_OCR=true \
  --build-arg INSTALL_LOCAL_TRANSLATION=true \
  --build-arg INSTALL_LOCAL_LLM=true \
  --build-arg INSTALL_LOCAL_VISION=true \
  -t bharatvoice-worker .
```

On Render, pass the same build arguments to the Docker service that runs the worker. When the API and worker are separate services, configure the extras and environment variables on both. If one service runs the ARQ worker through `RUN_ARQ_WORKER=true`, the API image must include the same optional extras.

## Runtime settings

- Keep the existing Backblaze S3-compatible settings and `STORAGE_BACKEND=s3`. Do not switch document storage to local.
- Keep `LOCAL_MODEL_CACHE_DIR` on a persistent worker disk when one is already available. Without a persistent disk, model archives are re-downloaded after the worker instance is replaced/restarted; source documents remain in B2.
- `MATH_OCR_ENABLED=true` and `HANDWRITING_OCR_ENABLED=true` mean “use this feature automatically when its local artifact and optional dependency exist.” They do not download weights from public model hubs.
- `LOCAL_VISION_ENABLED=true` similarly auto-selects the local vision model only when its private B2 archive is present. The default preflight requires 12 GB RAM on CPU or 8 GB GPU memory. A smaller Render worker skips visual-model inference and keeps the image region marked for manual review.
- Translation and the local conceptual tutor load lazily when the relevant feature is used. Missing model files produce a clear unavailable response; they never fall back to paid hosted translation or chat.

Example local model build configuration does not include model weights in Git. Keep all actual model files in private B2 storage and verify the license and redistribution terms of each upstream checkpoint before packaging it.

## Known quality boundaries

1. A local TrOCR candidate is currently English-only. Other handwriting scripts remain OCR/review candidates until matching, evaluated local handwriting checkpoints are provisioned.
2. Qwen2.5-VL outputs are candidate descriptions. Labels, chart values, units, arrow directions and relationships must be checked against the source image.
3. Tesseract script detection can identify a script without knowing the language. Shared scripts require explicit user confirmation; script-compatible output is not represented as validated language recognition.
4. OCR/vision confidence scores and LLM second-pass checks are useful triage signals, not guarantees of correctness.
5. Public search snippets are not equivalent to reading and evaluating full source documents. Their original URLs are retained for user inspection.

Upstream implementation references: [Qwen2.5-VL official usage](https://github.com/QwenLM-corp/Qwen2.5-VL) and [Pix2Text](https://github.com/breezedeus/Pix2Text).
