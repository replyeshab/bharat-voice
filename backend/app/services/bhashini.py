import httpx
from app.core.config import settings

class ProviderNotConfigured(RuntimeError):
    pass
class ProviderError(RuntimeError):
    pass

class BhashiniClient:
    def __init__(self):
        if not settings.bhashini_inference_api_key:
            raise ProviderNotConfigured("BHASHINI inference credentials are not configured")
        self.url = settings.bhashini_api_url
        self.headers = {"Authorization": settings.bhashini_inference_api_key, "Content-Type": "application/json", "Accept": "*/*"}

    async def _compute(self, task_type: str, config: dict, text: str) -> dict:
        payload = {"pipelineTasks": [{"taskType": task_type, "config": config}], "inputData": {"input": [{"source": text}]}}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=8.0)) as client:
                response = await client.post(self.url, headers=self.headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise ProviderError("BHASHINI inference request failed. Check provider status, credentials and network.") from exc
        if not isinstance(data, dict) or not data.get("pipelineResponse"):
            raise ProviderError("BHASHINI returned an unexpected response")
        return data

    async def translate(self, text: str, source_language: str, target_language: str) -> str:
        service = settings.bhashini_translation_service_id
        if not service:
            raise ProviderNotConfigured("BHASHINI translation service ID is not configured")
        data = await self._compute("translation", {"language": {"sourceLanguage": source_language, "targetLanguage": target_language}, "serviceId": service}, text)
        try:
            result = data["pipelineResponse"][0]["output"][0]["target"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("BHASHINI translation response did not contain translated text") from exc
        if not isinstance(result, str) or not result.strip():
            raise ProviderError("BHASHINI returned an empty translation")
        return result

    async def detect_language(self, text: str) -> tuple[str, float] | None:
        service = settings.bhashini_language_detection_service_id
        if not service:
            return None
        data = await self._compute("txt-lang-detection", {"serviceId": service}, text[:4000])
        try:
            prediction = data["pipelineResponse"][0]["output"][0]["langPrediction"][0]
            code = str(prediction["langCode"])
            confidence = float(prediction["langScore"])
            return code, max(0.0, min(confidence, 1.0))
        except (KeyError, IndexError, TypeError, ValueError):
            return None
