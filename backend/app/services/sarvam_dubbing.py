"""Client for Sarvam's asynchronous video dubbing API."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings


DUBBING_LANGUAGE_CODES = {
    "en": "en-IN",
    "as": "as-IN",
    "bn": "bn-IN",
    "gu": "gu-IN",
    "hi": "hi-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "mr": "mr-IN",
    "or": "or-IN",
    "pa": "pa-IN",
    "ta": "ta-IN",
    "te": "te-IN",
}


class DubbingNotConfigured(RuntimeError):
    pass


class DubbingProviderError(RuntimeError):
    pass


def normalize_dubbing_language(code: str, *, allow_auto: bool = False) -> str:
    normalized = code.strip().lower().replace("_", "-")
    if allow_auto and normalized == "auto":
        return "auto"
    short_code = normalized.split("-", 1)[0]
    if short_code not in DUBBING_LANGUAGE_CODES:
        raise ValueError(
            "Video dubbing currently supports English, Assamese, Bengali, Gujarati, Hindi, "
            "Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu."
        )
    return DUBBING_LANGUAGE_CODES[short_code]


class SarvamDubbingClient:
    def __init__(self) -> None:
        if not settings.sarvam_api_key:
            raise DubbingNotConfigured("SARVAM_API_KEY is not configured on the backend.")
        self.base_url = settings.sarvam_api_base_url.rstrip("/") + "/dubbing"
        self.headers = {"api-subscription-key": settings.sarvam_api_key}

    @staticmethod
    def _error_message(response: httpx.Response, stage: str) -> str:
        detail = ""
        try:
            body = response.json()
            detail = body.get("error") or body.get("message") or body.get("detail") or ""
            if isinstance(detail, dict):
                detail = detail.get("message") or detail.get("code") or ""
            detail = str(detail)[:240]
        except ValueError:
            pass
        message = f"Sarvam Dubbing returned HTTP {response.status_code} during {stage}."
        return f"{message} {detail}".strip()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, str | int] | None = None,
        timeout: float = 60.0,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout, connect=15.0),
            ) as client:
                response = await client.request(
                    method,
                    self.base_url + path,
                    headers=self.headers,
                    json=json_body,
                    params=params,
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise DubbingProviderError(self._error_message(exc.response, path)) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise DubbingProviderError(
                f"Could not reach Sarvam Dubbing during {path}. Check the provider connection."
            ) from exc
        if not isinstance(payload, dict):
            raise DubbingProviderError("Sarvam Dubbing returned an unexpected response.")
        return payload

    async def create_job(
        self,
        *,
        source_language: str,
        target_language: str,
        filename: str,
    ) -> tuple[str, str]:
        source = normalize_dubbing_language(source_language, allow_auto=True)
        target = normalize_dubbing_language(target_language)
        if source == target:
            raise ValueError("Choose a target language different from the video source language.")

        payload = await self._request(
            "POST",
            "/jobs",
            json_body={
                "src_lang": source,
                "target_langs": [target],
                "export_options": ["video", "srt"],
                "voice_cloning": True,
                "num_speakers": 1,
                "editor_flow": False,
                "job_name": filename[:120],
            },
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            raise DubbingProviderError("Sarvam Dubbing did not return a job and upload URL.")
        job_id = data.get("job_id")
        upload_url = data.get("upload_url")
        if not isinstance(job_id, str) or not job_id or not isinstance(upload_url, str) or not upload_url:
            raise DubbingProviderError("Sarvam Dubbing returned an incomplete upload response.")
        return job_id, upload_url

    async def upload_media(self, upload_url: str, content: bytes, content_type: str) -> None:
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(900.0, connect=30.0),
                follow_redirects=True,
            ) as client:
                response = await client.put(
                    upload_url,
                    content=content,
                    headers={
                        "Content-Type": content_type,
                        "x-ms-blob-type": "BlockBlob",
                    },
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DubbingProviderError(
                self._error_message(exc.response, "media upload")
            ) from exc
        except httpx.HTTPError as exc:
            raise DubbingProviderError("The video could not be uploaded to Sarvam storage.") from exc

    async def start_job(self, job_id: str) -> dict[str, Any]:
        return await self._request("POST", f"/jobs/{job_id}/start", json_body={})

    async def get_live_status(self, job_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/jobs/{job_id}/live-status", timeout=45.0)

    async def get_export_status(self, job_id: str) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/jobs/{job_id}/export-status",
            params={"limit": 100},
            timeout=45.0,
        )

    async def download_export(self, url: str) -> bytes:
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(900.0, connect=30.0),
                follow_redirects=True,
            ) as client:
                response = await client.get(url)
                response.raise_for_status()
                if not response.content:
                    raise DubbingProviderError("Sarvam returned an empty dubbing export.")
                return response.content
        except httpx.HTTPStatusError as exc:
            raise DubbingProviderError(
                self._error_message(exc.response, "export download")
            ) from exc
        except httpx.HTTPError as exc:
            raise DubbingProviderError("The dubbed export could not be downloaded from Sarvam.") from exc
