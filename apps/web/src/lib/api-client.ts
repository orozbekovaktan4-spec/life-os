export interface DependencyHealth {
  status: string;
  detail?: string | null;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  dependencies: Record<string, DependencyHealth>;
}

export type CaptureSourceType =
  | "text"
  | "voice_transcript"
  | "link"
  | "image_metadata";

export interface CaptureItem {
  id: string;
  user_id: string;
  device_id: string | null;
  source_type: CaptureSourceType | string;
  raw_content: string;
  content_hash: string | null;
  idempotency_key: string | null;
  status: "pending" | "processing" | "processed" | "failed" | string;
  processing_attempts: number;
  error_message: string | null;
  processed_at: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CaptureListResponse {
  items: CaptureItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface CaptureCreatePayload {
  source_type?: CaptureSourceType;
  raw_content: string;
  idempotency_key?: string;
  metadata_json?: Record<string, unknown>;
}

export interface MemoryItem {
  id: string;
  user_id: string;
  title: string;
  content: string;
  memory_type: string;
  origin: string;
  status: string;
  confidence: number | null;
  is_user_edited: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface MemorySourceItem {
  id: string;
  capture_id: string;
  excerpt: string | null;
  capture_raw_content: string | null;
  capture_source_type: string | null;
  created_at: string;
}

export interface RelationshipItem {
  id: string;
  source_memory_id: string;
  target_memory_id: string;
  relation_type: string;
  weight: number;
  rationale: string | null;
  created_at: string;
}

export interface MemoryDetail extends MemoryItem {
  sources: MemorySourceItem[];
  outgoing_relationships: RelationshipItem[];
  incoming_relationships: RelationshipItem[];
}

export interface MemoryListResponse {
  items: MemoryItem[];
  total: number;
  limit: number;
  offset: number;
}

export type SearchMode = "semantic" | "keyword" | "hybrid";

export interface MemorySearchHit {
  memory: MemoryItem;
  score: number;
  match_type: string;
}

export interface MemorySearchResponse {
  query: string;
  mode: SearchMode;
  results: MemorySearchHit[];
}

export interface ChatSessionItem {
  id: string;
  title: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessageRecord {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ChatCitation {
  memory_id: string;
  capture_id: string;
  title: string;
  excerpt: string | null;
}

export interface ChatAnswerResponse {
  user_message: ChatMessageRecord;
  assistant_message: ChatMessageRecord;
  citations: ChatCitation[];
  provider: string;
  model: string;
}

export interface ChatSessionDetail extends ChatSessionItem {
  messages: ChatMessageRecord[];
}

export interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

export interface ApiClientConfig {
  baseUrl?: string;
  getToken?: () => string | null;
}

export class LifeOSApiClient {
  private readonly baseUrl: string;
  private readonly getToken: () => string | null;

  constructor(config: ApiClientConfig = {}) {
    this.baseUrl = (
      config.baseUrl ??
      process.env.NEXT_PUBLIC_API_URL ??
      "http://localhost:8000"
    ).replace(/\/+$/, "");
    this.getToken =
      config.getToken ??
      (() => process.env.NEXT_PUBLIC_DEV_AUTH_TOKEN ?? null);
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (init.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

    const token = this.getToken();
    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!response.ok) {
      let message = `Request failed with status ${response.status}`;
      let code = "http_error";
      try {
        const body = (await response.json()) as ApiErrorPayload;
        if (body.error?.message) message = body.error.message;
        if (body.error?.code) code = body.error.code;
      } catch {
        // Fallback to HTTP status message when body is not JSON
      }
      throw new ApiClientError(message, response.status, code);
    }

    return (await response.json()) as T;
  }

  async getHealth(): Promise<HealthResponse> {
    return this.request<HealthResponse>("/api/v1/health");
  }

  async createCapture(payload: CaptureCreatePayload): Promise<CaptureItem> {
    return this.request<CaptureItem>("/api/v1/captures", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listCaptures(limit = 20, offset = 0): Promise<CaptureListResponse> {
    return this.request<CaptureListResponse>(
      `/api/v1/captures?limit=${limit}&offset=${offset}`
    );
  }

  async getCapture(captureId: string): Promise<CaptureItem> {
    return this.request<CaptureItem>(`/api/v1/captures/${captureId}`);
  }

  async retryCapture(captureId: string): Promise<CaptureItem> {
    return this.request<CaptureItem>(`/api/v1/captures/${captureId}/retry`, {
      method: "POST",
    });
  }

  async listMemories(limit = 20, offset = 0): Promise<MemoryListResponse> {
    return this.request<MemoryListResponse>(
      `/api/v1/memories?limit=${limit}&offset=${offset}`
    );
  }

  async getMemoryDetail(memoryId: string): Promise<MemoryDetail> {
    return this.request<MemoryDetail>(`/api/v1/memories/${memoryId}`);
  }

  async searchMemories(
    query: string,
    mode: SearchMode = "hybrid",
    limit = 10
  ): Promise<MemorySearchResponse> {
    const params = new URLSearchParams({
      q: query,
      mode,
      limit: String(limit),
    });
    return this.request<MemorySearchResponse>(
      `/api/v1/memories/search?${params.toString()}`
    );
  }

  async createChatSession(): Promise<ChatSessionItem> {
    return this.request<ChatSessionItem>("/api/v1/chat/sessions", { method: "POST" });
  }

  async listChatSessions(): Promise<{ items: ChatSessionItem[] }> {
    return this.request<{ items: ChatSessionItem[] }>("/api/v1/chat/sessions?limit=1");
  }

  async getChatSession(sessionId: string): Promise<ChatSessionDetail> {
    return this.request<ChatSessionDetail>(`/api/v1/chat/sessions/${sessionId}`);
  }

  async askQuestion(sessionId: string, content: string): Promise<ChatAnswerResponse> {
    return this.request<ChatAnswerResponse>(`/api/v1/chat/sessions/${sessionId}/messages`, {
      method: "POST",
      body: JSON.stringify({ content }),
    });
  }
}

export const apiClient = new LifeOSApiClient();
