"""Layout-aware OCR through Sarvam Vision Document AI.

Parse returns page blocks with reading order, layout tags, bounding boxes and
per-block confidence. The original upload remains in private storage so later
vision passes can inspect only the detected visual regions.
"""
from __future__ import annotations

import asyncio
import io
import time
from typing import Any

import fitz
import httpx

from app.core.config import settings
from app.services.sarvam import LANGUAGE_CODES


class SarvamDocumentAINotConfigured(RuntimeError):
    pass


class SarvamDocumentAIError(RuntimeError):
    pass


MAX_PAGES_PER_PARSE_JOB = 20
TERMINAL_STATES = {"completed", "partially_completed", "failed", "rejected"}


class SarvamDocumentAIClient:
    def __init__(self) -> None:
        if not settings.sarvam_api_key:
            raise SarvamDocumentAINotConfigured(
                "Sarvam Vision Document AI requires SARVAM_API_KEY."
            )
        self.base_url = settings.sarvam_api_base_url.rstrip("/")
        self.headers = {"api-subscription-key": settings.sarvam_api_key}

    async def _json_request(
        self,
        method: str,
        path: str,
        *,
        timeout: float = 30.0,
        **kwargs: Any,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(timeout, connect=15.0),
            ) as client:
                response = await client.request(
                    method,
                    path,
                    headers=self.headers,
                    **kwargs,
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            try:
                body = exc.response.json()
                detail = body.get("message") or body.get("error") or body.get("detail") or ""
                if isinstance(detail, dict):
                    detail = detail.get("message") or detail.get("code") or str(detail)
                detail = str(detail)[:300]
            except (ValueError, AttributeError):
                detail = ""
            label = (
                "Sarvam Document AI rejected the API key or access."
                if status in {401, 403}
                else "Sarvam Document AI credits or billing are unavailable."
                if status == 402
                else "Sarvam Document AI rate limit reached."
                if status == 429
                else f"Sarvam Document AI returned HTTP {status}."
            )
            raise SarvamDocumentAIError(f"{label} {detail}".strip()) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise SarvamDocumentAIError(
                "Could not reach Sarvam Vision Document AI. Check backend network access and provider status."
            ) from exc

        if not isinstance(payload, dict):
            raise SarvamDocumentAIError("Sarvam Document AI returned an invalid response.")
        return payload

    @staticmethod
    def _language(code: str) -> str:
        normalized = (code or "en").strip().lower().replace("_", "-").split("-", 1)[0]
        mapped = LANGUAGE_CODES.get(normalized)
        if not mapped:
            raise SarvamDocumentAIError(
                f"Sarvam Vision does not have a configured language mapping for '{code}'."
            )
        return mapped

    @staticmethod
    def _pdf_batches(content: bytes) -> list[tuple[bytes, int]]:
        if not content:
            raise SarvamDocumentAIError("The PDF is empty.")
        try:
            with fitz.open(stream=content, filetype="pdf") as source:
                if not source.page_count:
                    raise SarvamDocumentAIError("The PDF contains no pages.")
                batches: list[tuple[bytes, int]] = []
                for start in range(0, source.page_count, MAX_PAGES_PER_PARSE_JOB):
                    part = fitz.open()
                    part.insert_pdf(
                        source,
                        from_page=start,
                        to_page=min(start + MAX_PAGES_PER_PARSE_JOB, source.page_count) - 1,
                    )
                    batches.append((part.tobytes(garbage=3, deflate=True), start))
                    part.close()
                return batches
        except SarvamDocumentAIError:
            raise
        except (fitz.FileDataError, RuntimeError, ValueError) as exc:
            raise SarvamDocumentAIError("The PDF could not be split for layout-aware OCR.") from exc

    async def _parse_batch(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        language: str,
    ) -> dict[str, Any]:
        job = await self._json_request(
            "POST",
            "/doc-ai/v1/job/parse",
            timeout=90.0,
            data={
                "language": language,
                "output_format": "json",
            },
            files={"file": (filename, content, content_type)},
        )
        job_id = job.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            raise SarvamDocumentAIError("Sarvam Document AI did not return a job ID.")

        deadline = time.monotonic() + 300.0
        status_payload: dict[str, Any] = {}
        while time.monotonic() < deadline:
            status_payload = await self._json_request(
                "GET",
                f"/doc-ai/v1/job/{job_id}/status",
                timeout=30.0,
            )
            state = str(status_payload.get("status") or "").lower()
            if state in TERMINAL_STATES:
                status_payload["status"] = state
                break
            await asyncio.sleep(3.0)
        else:
            raise SarvamDocumentAIError(
                "Sarvam Vision Document AI exceeded the five-minute processing window."
            )

        if status_payload.get("status") not in {"completed", "partially_completed"}:
            error = status_payload.get("error") or status_payload.get("message") or "Document parsing failed."
            raise SarvamDocumentAIError(str(error)[:400])

        return await self._json_request(
            "GET",
            f"/doc-ai/v1/job/{job_id}/results",
            timeout=90.0,
        )

    @staticmethod
    def _documents(payload: dict[str, Any]) -> list[dict[str, Any]]:
        documents = payload.get("documents")
        if isinstance(documents, list):
            return [item for item in documents if isinstance(item, dict)]
        result = payload.get("result")
        if isinstance(result, dict) and isinstance(result.get("documents"), list):
            return [item for item in result["documents"] if isinstance(item, dict)]
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("documents"), list):
            return [item for item in data["documents"] if isinstance(item, dict)]
        return []

    async def parse_document(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        language: str,
    ) -> dict[str, Any]:
        if not content:
            raise SarvamDocumentAIError("The uploaded document is empty.")
        language_code = self._language(language)
        if content_type == "application/pdf":
            batches = self._pdf_batches(content)
        elif content_type in {"image/png", "image/jpeg", "image/webp", "image/tiff"}:
            image_type = content_type
            image_content = content
            if content_type == "image/webp":
                try:
                    from PIL import Image

                    converted = io.BytesIO()
                    with Image.open(io.BytesIO(content)) as image:
                        image.convert("RGB").save(converted, format="JPEG", quality=94)
                    image_content = converted.getvalue()
                    image_type = "image/jpeg"
                except (OSError, ValueError) as exc:
                    raise SarvamDocumentAIError("The WEBP image could not be converted for Document AI.") from exc
            batches = [(image_content, 0)]
            content_type = image_type
        else:
            raise SarvamDocumentAIError(
                "Sarvam Vision Document AI accepts PDF, PNG, JPEG, WEBP or TIFF."
            )

        all_pages: list[dict[str, Any]] = []
        warnings: list[str] = []
        for batch_content, page_offset in batches:
            batch_type = "application/pdf" if content_type == "application/pdf" else content_type
            payload = await self._parse_batch(
                batch_content,
                filename if len(batches) == 1 else f"{filename}-pages-{page_offset + 1}",
                batch_type,
                language_code,
            )
            documents = self._documents(payload)
            if not documents:
                raise SarvamDocumentAIError(
                    "Sarvam Document AI returned no structured page blocks."
                )
            for document in documents:
                batch_page_index = 0
                for page in document.get("pages", []) if isinstance(document.get("pages"), list) else []:
                    if not isinstance(page, dict):
                        continue
                    page_num = page.get("page_num") or page.get("page_number") or batch_page_index + 1
                    batch_page_index += 1
                    blocks: list[dict[str, Any]] = []
                    raw_blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
                    for block in raw_blocks:
                        if not isinstance(block, dict):
                            continue
                        text = block.get("text")
                        blocks.append({
                            "block_id": str(block.get("block_id") or ""),
                            "text": text if isinstance(text, str) else "",
                            "layout_tag": str(block.get("layout_tag") or "unknown"),
                            "reading_order": block.get("reading_order"),
                            "coordinates": block.get("coordinates"),
                            "bbox_norm": block.get("bbox_norm"),
                            "confidence": block.get("confidence"),
                        })
                    blocks.sort(
                        key=lambda item: (
                            item["reading_order"] is None,
                            item["reading_order"] if isinstance(item["reading_order"], (int, float)) else 0,
                        )
                    )
                    all_pages.append({
                        "page_num": int(page_num) + page_offset,
                        "image_width": page.get("image_width") or page.get("width"),
                        "image_height": page.get("image_height") or page.get("height"),
                        "blocks": blocks,
                        "partial": bool(page.get("partial", False)),
                    })
                if document.get("warnings"):
                    warnings.extend(str(item)[:250] for item in document["warnings"][:10])

        all_pages.sort(key=lambda item: item["page_num"])
        text_pages = []
        for page in all_pages:
            page_text = "\n".join(
                block["text"].strip()
                for block in page["blocks"]
                if block["text"].strip()
            )
            if page_text:
                text_pages.append(f"--- Page {page['page_num']} ---\n{page_text}")

        extracted_text = "\n\n".join(text_pages).strip()
        if not extracted_text:
            raise SarvamDocumentAIError(
                "Sarvam Vision could not extract readable text from this document."
            )

        return {
            "text": extracted_text[:100000],
            "structure": {
                "provider": "Sarvam Vision Document AI",
                "language": language_code,
                "pages": all_pages,
                "warnings": warnings,
            },
        }
