import type { AskRequest, AskResponse, HealthResponse } from "./types";

export class ApiError extends Error {
  status: number;
  requestId?: string;

  constructor(message: string, status: number, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.requestId = requestId;
  }
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`, { signal });
  const data = (await res.json()) as HealthResponse;
  return data;
}

export async function askDocs(
  payload: AskRequest,
  signal?: AbortSignal,
): Promise<{ data: AskResponse; latencyMs: number }> {
  const start = performance.now();
  const body: AskRequest = {
    question: payload.question,
    top_k: payload.top_k,
  };
  if (payload.version) {
    body.version = payload.version;
  }

  const res = await fetch(`${API_BASE}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  const latencyMs = Math.round(performance.now() - start);
  const headerReqId = res.headers.get("X-Request-ID") ?? undefined;

  if (!res.ok) {
    let message = `Request failed with HTTP ${res.status}`;
    let requestId = headerReqId;
    try {
      const errBody = (await res.json()) as {
        detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
        request_id?: string;
      };
      requestId = errBody.request_id ?? requestId;
      if (typeof errBody.detail === "string") {
        message = errBody.detail;
      } else if (Array.isArray(errBody.detail) && errBody.detail.length > 0) {
        message = errBody.detail
          .map((item) => {
            const loc = item.loc ? `${item.loc.slice(1).join(".")}: ` : "";
            return `${loc}${item.msg ?? "invalid value"}`;
          })
          .join("; ");
      }
    } catch {
      // Keep default HTTP error message when response body is not JSON.
    }
    throw new ApiError(message, res.status, requestId);
  }

  const data = (await res.json()) as AskResponse;
  return { data, latencyMs };
}
