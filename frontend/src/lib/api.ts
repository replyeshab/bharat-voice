const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "include",
    cache: "no-store",
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      // Keep the status-based message if the response body is not JSON.
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export type DocumentRecord = {
  id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  status: "queued" | "processing" | "completed" | "failed";
  detected_language: string | null;
  language_confidence: number | null;
  error_message: string | null;
  created_at: string;
};

export type LanguageCapability = {
  status: string;
  provider: string | null;
};
export type LanguageRecord = {
  code: string;
  name: string;
  native: string;
  ecosystem_reference?: string;
  group: "major" | "northeast" | "tribal";
  capabilities: {
    ocr: LanguageCapability;
    translation: LanguageCapability;
    speech_recognition: LanguageCapability;
    text_to_speech: LanguageCapability;
  };
};
