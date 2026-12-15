# CPU-first local worker (no rented GPU)

This runbook keeps the public website and API hosted while running the document-intelligence worker on an existing computer. It avoids renting a GPU and avoids paid OCR/vision/chat/translation inference APIs. It does **not** make third-party hosting, storage, bandwidth, electricity or existing free-tier limits inherently free.

### Render and local Docker build memory

Both Dockerfiles install PyTorch from the CPU wheel index before the remaining model extras, so a CPU deployment does not pull CUDA runtime dependencies. They also install `llama-cpp-python` from the maintainers' prebuilt CPU wheel index with `--only-binary`, so a missing compatible wheel fails immediately instead of triggering a lengthy C++ source build. CMake/native compilation remains limited to one concurrent job for any other package that needs it. The local worker image still includes the full PaddleOCR-VL, Qwen, IndicTrans2 and GGUF runtime; these changes only constrain installation/build behavior and do not remove model capabilities.

If a build still reaches the platform memory ceiling, inspect the last package/build step in the Render build log before changing service plans. Render distinguishes build-time out-of-memory errors from runtime memory exhaustion; they require different fixes.

# What stays online and what runs locally

- Vercel continues to host the frontend.
- Render continues to host the FastAPI API.
- The existing Redis queue and PostgreSQL database remain the shared job/result stores.
- Backblaze B2 remains the private upload and model-archive store.
- The ARQ worker runs on the local computer in CPU-only mode. It connects outbound to Redis, PostgreSQL and B2; it exposes no public port.

When the computer is off or disconnected, document jobs stay queued and are processed when the worker reconnects. This is a development/low-volume arrangement, not an always-available production worker.

## Hard prerequisites — verify before downloading models

1. The computer must have enough **memory available to the worker container**. The current local-vision readiness gate requires at least 32 GB container RAM when CUDA is unavailable. Installed system RAM is not the same as RAM allocated to Docker Desktop. A host with 32 GB installed may not be able to give the container the full 32 GB while Windows is running; 64 GB system RAM gives more headroom but is not itself a guarantee.
2. Calculate required disk from the actual compressed archive sizes plus expanded sizes and extraction headroom. The provisioning examples allow up to 44 GB compressed and 78 GB expanded across all four artifacts in aggregate. If the archives approach those bounds, plan for roughly 150 GB free disk; actual requirements may be much lower.
3. The four private B2 archives must exist and their SHA-256 values must match `LOCAL_MODEL_ARTIFACTS_JSON`. The worker refuses to become ready when any required model is missing, corrupt or incompatible.
4. The local computer must be able to reach the **public/external** PostgreSQL and Redis endpoints over the internet. Render internal-only `*.internal` addresses will not work from a laptop. Do not expose Redis/PostgreSQL publicly without TLS and authentication. If the current services do not offer an authenticated external connection, stop here rather than opening firewall ports or creating an insecure tunnel.

The 32 GB threshold is a startup gate, not a speed promise. CPU inference for Qwen2.5-VL and PaddleOCR-VL can be slow. A smaller machine must not bypass the readiness check; it needs a separately evaluated smaller-model design.

## 1. Prepare Docker Desktop on Windows

Install Docker Desktop if it is not already installed, start it, and verify in PowerShell:

```powershell
docker --version
docker compose version
```

In Docker Desktop, open **Settings → Resources** and make sure the memory limit assigned to Docker is at least 32 GB only if your computer genuinely has that much memory available. Do not over-allocate memory that Windows needs.

## 2. Get the latest repository

From PowerShell, in your existing clone:

```powershell
git switch main
git pull origin main
```

If you do not have a local clone yet:

```powershell
git clone https://github.com/replyeshab/bharat-voice.git
cd bharat-voice
```

## 3. Verify the four model archives in private B2

Required archive keys (all private):

| Manifest key | Expected archive contents |
|---|---|
| `document_parser` | `layout/` and `vl_rec/` |
| `local_vision` | Complete Qwen2.5-VL Hugging Face snapshot, including config, processor/tokenizer files and weights |
| `local_llm` | Exactly one compatible `.gguf` chat model |
| `indictrans2` | `en-indic/`, `indic-en/`, `indic-indic/` |

Do not upload a cache consisting only of symlinks or model-name pointers. Calculate SHA-256 on the final archive bytes after packaging. Use the exact object keys and hashes in the manifest. Do not invent hashes or use the example values.

## 4. Create the private worker environment file

Copy the safe template and edit it locally:

```powershell
Copy-Item .env.worker.example .env.worker
notepad .env.worker
```

Copy the relevant values from the existing hosted API environment into `.env.worker`: database URL, Redis URL, B2 endpoint/region/bucket/key credentials, secret key, frontend origin and API hostname. Use the public/external PostgreSQL and Redis connection strings, not internal-only service URLs.

Fill the blank connection/credential values and replace all four SHA-256 placeholders with the real archive hashes. Keep the JSON value on one line. The project `.gitignore` excludes `.env.worker`; do not remove that protection. Never paste this file or its secrets into chat, screenshots, GitHub issues or commits.

## 5. Build and start the CPU worker

From the repository root:

```powershell
docker compose -f docker-compose.cpu-worker.yml build
docker compose -f docker-compose.cpu-worker.yml up -d
docker compose -f docker-compose.cpu-worker.yml logs -f --tail=200
```

The Compose file forces `CUDA_VISIBLE_DEVICES=""`, `DOCUMENT_PARSER_DEVICE=cpu` and `MATH_OCR_DEVICE=cpu`. The existing ARQ worker is configured with `max_jobs = 1`, so one document is processed at a time. No port is published.

Look for the startup log event `document_intelligence_backbone_ready`. If startup fails, read the first model/resource error and fix that cause; do not turn off the resource gate or mark incomplete jobs as complete.

To stop the worker without deleting its cached model volume:

```powershell
docker compose -f docker-compose.cpu-worker.yml down
```

Do not add `-v`; that would delete the named model-cache volume and force the archives to be downloaded and extracted again.

## 6. Stop the duplicate Render worker only after local readiness

The current Render entrypoint starts an ARQ worker by default. After the local CPU worker has reached `document_intelligence_backbone_ready` and can process a test job, set this environment variable on the Render API service:

```text
RUN_ARQ_WORKER=false
```

Redeploy the Render API. The API remains online; only its embedded worker is disabled. Do not set this before a separate worker is confirmed healthy, or queued jobs will not be processed.

## 7. Verify accuracy, not just “job completed”

Use a small, consented test set with known answers. Include printed pages, neat handwriting, cursive handwriting, mixed handwritten/printed pages, fractions, exponents, negative signs, matrices, multi-line derivations, labelled diagrams, arrows, charts and at least two supported scripts.

For each file:
- Compare transcription to a human-reviewed reference using CER and WER; report handwriting separately from print and each language separately.
- Check formula exact match without normalizing away case, signs, operators, indices, bounds, brackets, matrix dimensions or entry order.
- Check diagram labels, arrows and relationships against the original image.
- Check page citations and confirm every generated derivation step is supported by the cited page.
- Confirm ambiguous or unreadable regions are marked for review rather than guessed.

Keep Paddle OCR as the immutable primary transcription. Qwen handwriting, LaTeX and diagram outputs remain unverified candidates until human review. Agreement between two models is not proof that an equation is correct. Do not advertise “perfect” or “production-accurate” handwriting/math OCR until held-out results meet the targets in [ACCURACY_BENCHMARK.md](ACCURACY_BENCHMARK.md).

## Zero-spend boundary

This arrangement does not rent a GPU and does not call hosted OCR, vision, chat or translation inference providers for document processing. It still uses your own computer's electricity and internet, consumes B2 storage/bandwidth, and depends on the usage limits and billing status of your existing Vercel/Render/database/Redis/B2 services. Keep unrelated paid speech/video features disabled while testing the free document pipeline.
