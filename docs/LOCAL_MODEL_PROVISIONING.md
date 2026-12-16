# BharatVoice offline model provisioning

BharatVoice uses capability-specific local model bundles. The ARQ queue worker does not download or load every model at startup. The document parser bundle is required when a PDF/image OCR job executes; Qwen vision, the local GGUF tutor and IndicTrans2 are staged only when their respective features are requested. A missing specialist bundle disables that specialist capability and reports it as unavailable; a missing parser bundle fails the OCR job explicitly. No model stage may silently fabricate output or claim success without processing.

See `docs/CAPABILITY_BASED_DOCUMENT_PIPELINE.md` for the runtime boundaries and missing-model behavior.

The document pipeline performs local page layout and region routing, multilingual text extraction, equations/formulas, tables and charts. PaddleOCR-VL image-block OCR is explicitly enabled so labels and text inside scanned figures are included in the primary page extraction where legible. Formula/equation regions are additionally cropped and routed to local Qwen2.5-VL for a separate LaTeX transcription candidate; the candidate is stored beside, and never overwrites, the original PaddleOCR-VL formula text. Low-confidence text regions and blocks explicitly labelled as handwriting are separately routed to Qwen for original-script transcription candidates. In addition, every parsed page receives a page-level handwriting screen so neat/high-confidence handwriting missed by layout labels can still be surfaced as a separate unverified candidate. Printed-only pages do not expose a handwriting transcription candidate. The same local vision model describes image/diagram/chart regions, including visible labels and relationships as unverified observations. Handwriting quality remains experimental and must be measured by script and document type. The learning workspace uses the local GGUF tutor, evidence checks, source-page references and local IndicTrans2 translation. Public web search remains a separate on-demand research tool; it does not process uploaded documents.

## Required private B2 model archives

Upload four gzip-compressed tar archives (.tar.gz) to the existing private Backblaze bucket. All keys must begin with private/models/. The configured SHA-256 must match the exact uploaded archive bytes.

| Manifest key | Required archive structure | Purpose |
|---|---|---|
| document_parser | layout/ and vl_rec/ at archive root, both populated | PaddleOCR-VL 1.8 with PP-DocLayoutV4 and its local vision-language recogniser |
| local_vision | A complete Qwen2.5-VL Hugging Face snapshot at archive root, including config.json, processor/tokenizer files and model weights | Required descriptions of figures/diagrams/charts and original-script transcription candidates for handwritten or low-confidence text regions |
| local_llm | Exactly one .gguf chat model file in the archive | Required local conceptual tutor and answer-verification pass |
| indictrans2 | en-indic/, indic-en/, indic-indic/ at archive root, each containing a complete local Hugging Face snapshot | Required offline translation in both directions and Indic-to-Indic |

The loader streams an archive to the worker cache only when its capability is invoked, verifies SHA-256 before extraction, rejects links/special files/path traversal, enforces archive and expansion limits, then atomically promotes the extracted directory. A missing manifest entry, absent B2 key, denied read, size-limit violation, checksum mismatch or invalid archive fails that capability's request; it does not block ARQ worker startup. The configured upper bounds are 32 GB compressed and 48 GB expanded per artifact; set lower per-artifact limits when possible.

### Preparing the PaddleOCR-VL bundle

Use a trusted staging machine with the same supported Python/runtime dependencies. Install the pinned document-parser extra, initialise PaddleOCR-VL 1.8 once with network access so its official model files are downloaded, then package the selected PP-DocLayoutV4 layout model and VL recognition model directories together at archive root:

    document-parser.tar.gz
    ├── layout/
    │   └── ... PP-DocLayoutV4 model files ...
    └── vl_rec/
        └── ... PaddleOCR-VL 1.8 recognition model files ...

The runtime sets layout_detection_model_dir and vl_rec_model_dir to these extracted local directories. Do not package a cache containing only model-name pointers or symlinks. The parser uses pipeline_version="v1.8", layout detection, chart recognition, image-block OCR (use_ocr_for_image_block=true), Markdown-formatted block content (format_block_content=true) and layout-deformation correction. Formula/equation crops are passed to the separate local Qwen LaTeX-candidate step. No model-hub download is permitted during document processing.

### Preparing the other bundles

For Qwen2.5-VL, package a complete local Hugging Face snapshot (not a symlinked cache):

    tar -czf qwen2.5-vl.tar.gz -C /path/to/qwen2.5-vl-snapshot .

For IndicTrans2, the archive root must contain the three family folders:

    tar -czf indictrans2.tar.gz -C /path/to/indictrans2-models en-indic indic-en indic-indic

For the local tutor, select a quantized GGUF model with a chat template supported by llama.cpp:

    tar -czf local-learning.tar.gz -C /path/to/gguf-model model-q4.gguf

Calculate actual hashes after the archives are final:

    sha256sum document-parser.tar.gz qwen2.5-vl.tar.gz indictrans2.tar.gz local-learning.tar.gz

Then configure LOCAL_MODEL_ARTIFACTS_JSON in the API/worker environment with the actual B2 keys and SHA-256 values:

    {
      "document_parser": {
        "key": "private/models/document-parser.tar.gz",
        "sha256": "<64-character-actual-sha256>",
        "max_bytes": 8000000000,
        "max_unpacked_bytes": 14000000000
      },
      "local_vision": {
        "key": "private/models/qwen2.5-vl.tar.gz",
        "sha256": "<64-character-actual-sha256>",
        "max_bytes": 8000000000,
        "max_unpacked_bytes": 16000000000
      },
      "local_llm": {
        "key": "private/models/local-learning.tar.gz",
        "sha256": "<64-character-actual-sha256>",
        "max_bytes": 4000000000,
        "max_unpacked_bytes": 8000000000
      },
      "indictrans2": {
        "key": "private/models/indictrans2.tar.gz",
        "sha256": "<64-character-actual-sha256>",
        "max_bytes": 24000000000,
        "max_unpacked_bytes": 40000000000
      }
    }

The values above are shape examples, not real checksums or a statement that any model archive has already been uploaded. The actual B2 object key must match the `key` value exactly (including `private/models/`), and the checksum must be calculated from the final uploaded archive bytes. Keep actual model files and credentials out of Git. Review each upstream model's current license and redistribution terms before storing or packaging it.

## Docker/runtime requirements

Both backend/Dockerfile and backend/worker.Dockerfile install the complete offline runtime unconditionally. There are no build arguments to disable a backbone component. Each image installs the PaddleOCR-VL document-parser extra, CPU PaddlePaddle runtime, Transformers/PyTorch/Qwen vision stack, IndicTrans2 runtime, and llama.cpp GGUF runtime. The Dockerfiles include the system build libraries and Git needed by those packages.

Both images must be built from the same backend/pyproject.toml. Do not replace either image with a reduced OCR-only image or a hosted AI fallback configuration.

Use a persistent worker disk for LOCAL_MODEL_CACHE_DIR large enough for the expanded required archives plus temporary staging headroom. Every API/worker instance that executes a relevant feature must have the matching Python dependencies and private B2 access. Do not set RUN_ARQ_WORKER=false unless a separate, identically provisioned ARQ worker is deployed.

The local visual model preflight in this release requires at least 32 GB container RAM on CPU or 16 GB GPU memory. This is a conservative startup/runtime threshold, not a measured speed guarantee. PaddleOCR-VL 1.8 CPU parsing can be slow; benchmark the actual chosen model files, page sizes, concurrency and hardware before public rollout. A Render instance that does not meet these requirements must not be treated as a production document-intelligence worker.

## Behaviour and trust boundaries

- No hosted OCR, vision, chat or translation inference provider is used for the document-intelligence backbone. There is no paid-provider fallback.
- PaddleOCR-VL is the primary document parser. It returns structured layout blocks, reading order, page Markdown and candidate formula/table/chart content.
- Local Qwen descriptions are stored separately from verbatim OCR. Retrieval labels them as UNVERIFIED visual-model interpretations and includes page/region provenance.
- Handwriting, formulas, chart values and diagram relationships remain subject to source-image verification. Model output is not ground truth.
- Bengali-Assamese, Devanagari and Arabic-derived script overlap is not resolved by script detection alone. When local language identification cannot confidently identify the exact language, the UI must request confirmation rather than guessing.
- Source-grounded extractive notes remain the safe default summary. The local GGUF model powers conceptual explanations and a second-pass evidence check; that check is helpful but is not a mathematical proof or a zero-hallucination guarantee.
- Unsupported or unreadable content must retain review regions and uncertainty. A failed required model stage must fail the job instead of producing a misleading completed result.

## Evaluation before release

Build a representative held-out corpus of printed PDFs, photographs/scans, handwritten notes, maths-heavy pages, multi-column pages, tables, charts, diagrams and the target Indic languages/scripts. Store ground-truth transcripts and boxes privately with explicit consent.

Measure at least:
- CER/WER per language and per document type;
- handwritten versus printed accuracy separately;
- formula symbol/expression accuracy and LaTeX exact-match or normalized edit distance;
- table cell precision/recall and structure accuracy;
- chart value/axis/legend extraction accuracy;
- diagram label and relationship precision/recall;
- page/region coverage, reading order and unhandled-region rate;
- language ID accuracy, abstention quality and confusion matrices for shared scripts;
- grounded-summary claim support, citation coverage and unsupported-claim rate;
- p50/p95 latency, peak RAM/VRAM and worker failure rate.

Do not describe handwriting or visual understanding as production-validated until those language/task-specific evaluation gates pass.


## Low-VRAM optional vision worker

For an affordable CUDA worker, install the optional quantization extra only in the
vision worker environment (from the `backend/` directory):

`pip install -e ".[local-vision,local-vision-low-vram]"`

This enables NF4 4-bit Qwen loading when CUDA and bitsandbytes are available. Without
the extra, the loader uses the existing unquantized path and its higher VRAM floor.
The default document budget is two Qwen-enriched pages and four specialist crops per
page. Crops of the same task are processed in micro-batches of two (maximum four),
reducing repeated processor and model-call overhead while bounding activation memory.
OCR still runs for every accepted page. Tune with `LOCAL_VISION_MAX_PAGES`,
`LOCAL_VISION_MAX_REGIONS` and `LOCAL_VISION_BATCH_SIZE` only after measuring peak
VRAM, latency and recognition accuracy. A low-memory free GPU session is best used
for queued/batch enrichment, not as a permanently available production service.

Mathematical candidate verification is CPU-only and dependency-free. It intentionally
returns `unable_to_verify` for LaTeX and unsupported notation; it must not be
interpreted as a proof of a derivation. Chart axes, series and point values remain
unverified candidates linked to the original visual region.
