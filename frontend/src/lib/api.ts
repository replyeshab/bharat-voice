// Use a same-origin path. next.config.ts forwards this route to the Render API.
// Do not set NEXT_PUBLIC_API_URL to the Render domain: that makes the auth
// cookie cross-site and can prevent the browser from sending it on later calls.
const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function readError(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object") {
      const record = body as { detail?: unknown; message?: unknown };
      if (typeof record.detail === "string") return record.detail;
      if (typeof record.message === "string") return record.message;
    }
  } catch {
    // Keep a useful status-based message for non-JSON errors.
  }
  return `Request failed (${response.status})`;
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData) && !(options.body instanceof Blob) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(await readError(response), response.status);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export type ApiBlobResponse = {
  blob: Blob;
  headers: Headers;
};

export async function apiBlobResponse(path: string, options: RequestInit = {}): Promise<ApiBlobResponse> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(await readError(response), response.status);
  return { blob: await response.blob(), headers: response.headers };
}

export async function apiBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const result = await apiBlobResponse(path, options);
  return result.blob;
}

export type DocumentRecord = {
  id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  page_count?: number;
  status: "queued" | "processing" | "completed" | "failed";
  ocr_provider?: "google_vision" | "sarvam_vision" | "bodhan" | string;
  source_language: string;
  detected_language: string | null;
  language_confidence: number | null;
  error_message: string | null;
  created_at: string;
};

export type LanguageCapability = {
  status: string;
  provider: string | null;
  note?: string;
  quality?: "supported" | "mapped" | "validated" | "experimental" | "research";
  modes?: Array<"document" | "scene">;
  supported_modes?: Array<"document" | "scene">;
  providers?: Record<string, {
    supported: boolean;
    configured: boolean;
    modes?: Array<"document" | "scene">;
    quality?: "supported" | "preview" | "experimental" | "research";
  }>;
};
export type LanguageRecord = {
  code: string;
  name: string;
  native: string;
  script?: string;
  focus?: boolean;
  ecosystem_reference?: string;
  group: "major" | "northeast" | "tribal";
  capabilities: {
    ocr: LanguageCapability;
    translation: LanguageCapability;
    speech_recognition: LanguageCapability;
    text_to_speech: LanguageCapability;
  };
};
