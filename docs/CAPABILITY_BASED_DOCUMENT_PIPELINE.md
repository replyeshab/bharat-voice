# Capability-based document intelligence pipeline

## Why this change exists

The previous worker startup path downloaded and validated four large model archives
before ARQ could advertise health. That coupled queue availability to the presence of
the vision model, GGUF tutor and IndicTrans2 bundles, even when a queued job only
needed document parsing. It also made a small CPU deployment appear entirely offline
when one specialist model was unavailable.

The worker now starts without eagerly staging specialist artifacts. Each service
resolves its own model only when its capability is invoked:

| Capability | Required at job time | Missing-model behavior |
|---|---|---|
| PDF/image parsing | PaddleOCR-VL parser bundle | The OCR job fails clearly; no empty success |
| Formula and diagram candidate enrichment | Local Qwen vision bundle and sufficient memory | Preserve original page/region evidence and mark it for review |
| Study explanations | Local GGUF tutor | Explanation request reports unavailable; source OCR remains available |
| Indic translation | IndicTrans2 bundle | Translation request reports unavailable; no paid fallback |

## Document processing flow

1. Validate and store the original file in private storage.
2. Parse each page with the local PaddleOCR-VL bundle.
3. Preserve source Markdown, structured blocks, page numbers, bounding boxes,
   reading order and parser confidence.
4. Route formula, diagram/chart and low-confidence/handwriting-like regions to Qwen
   only when the local vision model is provisioned.
5. Keep every Qwen transcription/description as an unverified candidate. Never
   overwrite the primary OCR transcript with a model interpretation.
6. If the vision model is missing or fails, retain the affected regions with
   `needs_human_review=true`; continue only when source OCR/layout evidence exists.
7. Do not send document content to a hosted OCR or vision provider.

Full-page handwriting audits are now selective: they run only when the page layout or
OCR has already surfaced uncertain or handwriting-like regions. This avoids invoking
a large vision model on every ordinary printed page. It may miss neat handwriting
that the primary parser labels as high-confidence printed text; measure this tradeoff
on the held-out handwriting benchmark before claiming handwriting coverage.

## Deployment profile

- **API / queue profile:** lightweight request handling, PostgreSQL, Redis/ARQ and
  private object storage. No model archive is loaded during worker startup.
- **CPU document profile:** PaddleOCR-VL runs only on a worker whose memory and CPU
  have been benchmarked for the chosen page limit and resolution.
- **Vision/GPU profile:** optional specialist worker/session for Qwen candidate
  enrichment. A free Colab/Kaggle session is suitable for controlled batch jobs and
  evaluation, not a guaranteed always-on production endpoint.
- **Learning/translation profile:** local GGUF and IndicTrans2 assets are loaded on
  demand by the service that needs them.

Do not deploy all heavyweight model runtimes on a small Render instance merely because
the worker now starts without the weights. Package size, import-time memory, actual
inference memory and latency still need measurement. The existing deployment images
and dependencies must be split only after CI verifies each service's dependency set.

## GPU and inference cost controls

The default visual inference budget is deliberately small:

- At most **2 pages per document** receive Qwen enrichment by default; for long documents, selected pages are spread across the document (first and last by default) instead of always enriching only the opening pages.
- At most **4 specialist regions per page** are sent to Qwen; formula crops are prioritised, then diagrams/charts, then handwriting/low-confidence candidates. Eligible crops are grouped by task and run in configurable micro-batches of 2 by default (maximum 4).
- Visual crops are capped at 512 × 28 × 28 processor pixels and generation limits are 160 tokens for visual descriptions, 384 for formula transcription and 512 for handwriting candidates. Same-task crops share one processor/model call per micro-batch, reducing repeated launch and tokenization overhead without creating unbounded batches.
- The primary PaddleOCR-VL extraction remains CPU-configurable and continues across all accepted pages; the Qwen budget affects only optional candidate enrichment.
- On CUDA workers, the loader uses NF4 4-bit quantization when the optional `local-vision-low-vram` extra (bitsandbytes + accelerate) is installed and enabled. Without it, the existing higher-memory BF16/full-precision path and configured VRAM floor apply.
- GPU memory is checked using **currently free VRAM**, not total card capacity. If the available memory is insufficient, the specialist stage stays unavailable and source OCR/layout is retained for review.

Install the optional low-VRAM extra only on a Linux CUDA worker:
`pip install -e ".[local-vision,local-vision-low-vram]"`.
Do not install it on the API/web service or a CPU-only worker. Quantization reduces memory use but can change recognition quality; benchmark formula, chart and handwriting accuracy against the unquantized baseline before making it the default production profile.

Override the conservative limits with `LOCAL_VISION_MAX_PAGES`, `LOCAL_VISION_MAX_REGIONS`, `LOCAL_VISION_BATCH_SIZE`, `LOCAL_VISION_4BIT_ENABLED`, `LOCAL_VISION_MIN_QUANTIZED_VRAM_GB` and `LOCAL_VISION_MIN_VRAM_GB`. Increasing page/region limits increases inference time and GPU consumption.

## Mathematical and chart candidates

Formula candidates now receive a separate CPU-only verification result. The verifier accepts only a restricted arithmetic AST (numbers, symbols, parentheses, addition, subtraction, multiplication, division by constants and small non-negative integer powers). It compares normalized equation polynomials up to a non-zero scalar. It never evaluates arbitrary Python or tries to interpret general LaTeX. Unsupported notation, matrices, functions, fractions written in LaTeX, implicit multiplication and ambiguous OCR return `unable_to_verify`; a mismatch is not silently corrected. Even a supported equivalence result remains review-required and checks candidate transcription against source OCR, not the correctness of a multi-step derivation.

Chart regions now preserve bounded candidate axes (label/unit), series/legend labels and explicitly legible x/y point strings. Unreadable or incomplete points are omitted rather than estimated. These values remain unverified model candidates tied to their source region; they are not a verified dataset.

## Accuracy and trust rules

- The original page image is the visual source of truth.
- Formula LaTeX, handwriting transcription, chart values and diagram relationships
  remain candidate interpretations until reviewed or benchmarked.
- Preserve page and region IDs, normalized coordinates, model identity and review
  state for each candidate.
- A missing specialist model is a partial capability, not permission to guess.
- A failed parser stage must not mark an OCR job complete.
- The LLM citation-verification pass is a review aid, not a mathematical proof.

## Release gates

Before public rollout, run the held-out tests in `docs/ACCURACY_BENCHMARK.md` and
record per-language/per-document-type CER/WER, formula exact match and edit distance,
diagram label/relationship F1, handwriting review recall, latency, peak RAM/VRAM and
worker failure rate. Report model-unavailable coverage separately from recognition
accuracy. Do not describe a capability as production-validated until those metrics
are measured.
