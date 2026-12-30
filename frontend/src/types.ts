export interface SourceItem {
  index: number;
  title: string;
  section: string;
  url: string;
  version: string;
  score: number;
  cited: boolean;
}

export interface AskRequest {
  question: string;
  version?: string | null;
  top_k?: number;
}

export interface AskResponse {
  answered: boolean;
  answer: string;
  refusal_reason: string | null;
  sources: SourceItem[];
  request_id: string;
}

export interface HealthResponse {
  status: "ok" | "empty" | "degraded" | string;
  store_ready: boolean;
  chunk_count: number;
  indexed_files: number;
  embed_provider: string;
  embed_model: string;
  llm_model: string;
  index_mismatch: boolean;
  mismatch_reason: string | null;
  versions: string[];
}

export interface ChatTurn {
  id: string;
  question: string;
  version: string | null;
  topK: number;
  timestamp: string;
  loading: boolean;
  latencyMs?: number;
  response?: AskResponse;
  error?: {
    status: number;
    message: string;
    requestId?: string;
  };
}
