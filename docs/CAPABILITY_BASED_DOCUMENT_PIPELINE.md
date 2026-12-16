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
