import { FormEvent, KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Database,
  ExternalLink,
  Layers,
  Loader2,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import { ApiError, askDocs, fetchHealth } from "./api";
import { AnswerText } from "./components/AnswerText";
import { SourceCard } from "./components/SourceCard";
import type { ChatTurn, HealthResponse } from "./types";

interface SamplePrompt {
  label: string;
  tag: string;
  question: string;
  version: string;
}

const SAMPLE_PROMPTS: SamplePrompt[] = [
  {
    label: "Path parameters (v2.1)",
    tag: "How-to",
    question: "How do I declare dynamic path parameters in curly braces?",
    version: "2.1",
  },
  {
    label: "Bearer JWT auth (v2.1)",
    tag: "Security",
    question: "How do I protect routes with Bearer JWT tokens using HTTPBearer?",
    version: "2.1",
  },
  {
    label: "Legacy syntax (v1.0)",
    tag: "Version filter",
    question: "How were path parameters written in legacy NovaAPI v1.0?",
    version: "1.0",
  },
  {
    label: "Out-of-scope check",
    tag: "Refusal",
    question: "What is the weather forecast in Tokyo tomorrow?",
    version: "",
  },
];

function formatTime(date: Date): string {
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);

  const [question, setQuestion] = useState("");
  const [selectedVersion, setSelectedVersion] = useState("");
  const [topK, setTopK] = useState(5);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [highlightedSource, setHighlightedSource] = useState<{
    turnId: string;
    index: number;
  } | null>(null);

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const loadHealth = useCallback(async () => {
    setHealthLoading(true);
    setHealthError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Backend unreachable");
    } finally {
      setHealthLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  const submitQuestion = useCallback(
    async (rawQuestion: string, versionOverride?: string) => {
      const trimmed = rawQuestion.trim();
      if (trimmed.length < 3 || trimmed.length > 500 || submitting) {
        return;
      }
      const versionToUse = versionOverride !== undefined ? versionOverride : selectedVersion;
      const normalizedVersion = versionToUse.trim() || null;

      const turnId = `turn_${Date.now()}_${Math.random().toString(16).slice(2, 7)}`;
      const newTurn: ChatTurn = {
        id: turnId,
        question: trimmed,
        version: normalizedVersion,
        topK,
        timestamp: formatTime(new Date()),
        loading: true,
      };

      setTurns((prev) => [...prev, newTurn]);
      setQuestion("");
      setSubmitting(true);

      try {
        const { data, latencyMs } = await askDocs({
          question: trimmed,
          version: normalizedVersion,
          top_k: topK,
        });
        setTurns((prev) =>
          prev.map((turn) =>
            turn.id === turnId
              ? { ...turn, loading: false, latencyMs, response: data }
              : turn,
          ),
        );
      } catch (err) {
        const errorInfo =
          err instanceof ApiError
            ? { status: err.status, message: err.message, requestId: err.requestId }
            : {
                status: 0,
                message: err instanceof Error ? err.message : "Network error",
              };
        setTurns((prev) =>
          prev.map((turn) =>
            turn.id === turnId ? { ...turn, loading: false, error: errorInfo } : turn,
          ),
        );
      } finally {
        setSubmitting(false);
        textareaRef.current?.focus();
      }
    },
    [selectedVersion, submitting, topK],
  );

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void submitQuestion(question);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submitQuestion(question);
    }
  };

  const handleCitationClick = (turnId: string, index: number) => {
    setHighlightedSource({ turnId, index });
    const el = document.getElementById(`src-${turnId}-${index}`);
    el?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    window.setTimeout(() => {
      setHighlightedSource((prev) =>
        prev && prev.turnId === turnId && prev.index === index ? null : prev,
      );
    }, 1800);
  };

  const handleSampleClick = (sample: SamplePrompt) => {
    void submitQuestion(sample.question, sample.version);
  };

  const trimmedLen = question.trim().length;
  const canSend = trimmedLen >= 3 && trimmedLen <= 500 && !submitting;

  const statusKind = healthError
    ? "offline"
    : health?.status === "ok"
      ? "ok"
      : health?.status === "empty"
        ? "warn"
        : "degraded";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <BookOpen size={18} />
          </div>
          <div>
            <h1>Docs Assistant</h1>
            <p className="brand-subtitle">Grounded RAG Verifier</p>
          </div>
        </div>

        <section className="panel">
          <div className="panel-header">
            <span className="panel-title">
              <Database size={13} />
              Index Health
            </span>
            <button
              type="button"
              className="icon-btn"
              onClick={() => void loadHealth()}
              disabled={healthLoading}
              title="Refresh health status"
              aria-label="Refresh health status"
            >
              <RefreshCw size={13} className={healthLoading ? "spin" : ""} />
            </button>
          </div>

          <div className="health-status-line">
            <span className={`status-dot is-${statusKind}`} />
            <span className="health-status-text">
              {healthError
                ? "API Unreachable"
                : health
                  ? health.status === "ok"
                    ? "Ready"
                    : health.status === "empty"
                      ? "Store Empty"
                      : "Degraded"
                  : "Checking..."}
            </span>
          </div>

          {healthError && <p className="health-error">{healthError}</p>}

          {health && (
            <dl className="health-grid">
              <div>
                <dt>Chunks</dt>
                <dd>{health.chunk_count}</dd>
              </div>
              <div>
                <dt>Files</dt>
                <dd>{health.indexed_files}</dd>
              </div>
              <div className="full-span">
                <dt>Embedder</dt>
                <dd className="mono">
                  {health.embed_provider} / {health.embed_model}
                </dd>
              </div>
              <div className="full-span">
                <dt>LLM</dt>
                <dd className="mono">{health.llm_model}</dd>
              </div>
            </dl>
          )}

          {health?.index_mismatch && health.mismatch_reason && (
            <div className="mismatch-banner">{health.mismatch_reason}</div>
          )}
        </section>

        <section className="panel">
          <div className="panel-header">
            <span className="panel-title">
              <Layers size={13} />
              Retrieval Settings
            </span>
          </div>

          <label className="control-label" htmlFor="version-select">
            Documentation version
          </label>
          <select
            id="version-select"
            className="select-input"
            value={selectedVersion}
            onChange={(e) => setSelectedVersion(e.target.value)}
          >
            <option value="">All versions</option>
            {(health?.versions ?? ["2.1", "1.0"]).map((ver) => (
              <option key={ver} value={ver}>
                v{ver}
              </option>
            ))}
          </select>

          <div className="slider-header">
            <label className="control-label" htmlFor="topk-slider">
              Top-K chunks
            </label>
            <span className="mono slider-value">{topK}</span>
          </div>
          <input
            id="topk-slider"
            type="range"
            min={1}
            max={10}
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            className="range-input"
          />
        </section>

        <section className="panel sample-panel">
          <div className="panel-header">
            <span className="panel-title">
              <Sparkles size={13} />
              Quick Verify Prompts
            </span>
          </div>
          <div className="sample-list">
            {SAMPLE_PROMPTS.map((sample) => (
              <button
                key={sample.label}
                type="button"
                className="sample-btn"
                onClick={() => handleSampleClick(sample)}
                disabled={submitting}
              >
                <span className="sample-btn-title">{sample.label}</span>
                <span className="sample-btn-tag">{sample.tag}</span>
              </button>
            ))}
          </div>
        </section>

        <div className="sidebar-footer">
          <button
            type="button"
            className="ghost-btn"
            onClick={() => setTurns([])}
            disabled={turns.length === 0}
          >
            <Trash2 size={13} />
            Clear chat
          </button>
          <a href="/docs" target="_blank" rel="noreferrer" className="ghost-btn">
            API Docs
            <ExternalLink size={12} />
          </a>
        </div>
      </aside>

      <main className="chat-main">
        <header className="chat-topbar">
          <div>
            <h2>Developer Documentation Chatbot</h2>
            <p className="topbar-meta">
              Strictly grounded answers with inline <span className="mono">[n]</span> citations and
              automatic refusal gating
            </p>
          </div>
          <div className="topbar-pills">
            {health &&
              (health.embed_provider === "stub" || health.llm_model.startsWith("stub")) && (
                <span
                  className="meta-pill is-stub"
                  title="Running offline stub mode — add OPENROUTER_API_KEY in .env for live LLM answers"
                >
                  Offline Stub Mode
                </span>
              )}
            <span className="meta-pill">
              Version: <strong>{selectedVersion ? `v${selectedVersion}` : "All"}</strong>
            </span>
            <span className="meta-pill">
              Top-K: <strong>{topK}</strong>
            </span>
          </div>
        </header>

        <div className="chat-scroll">
          {turns.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">
                <BookOpen size={28} />
              </div>
              <h3>Verify your RAG answers interactively</h3>
              <p>
                Ask a question about the indexed docs. Every supported response cites retrieved
                sections with similarity scores, and unsupported questions trigger an explicit
                refusal.
              </p>
              <div className="empty-cards">
                {SAMPLE_PROMPTS.map((sample) => (
                  <button
                    key={sample.label}
                    type="button"
                    className="empty-card"
                    onClick={() => handleSampleClick(sample)}
                    disabled={submitting}
                  >
                    <span className="empty-card-tag">{sample.tag}</span>
                    <span className="empty-card-q">{sample.question}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="turns-list">
              {turns.map((turn) => (
                <article key={turn.id} className="turn-block">
                  <div className="user-row">
                    <div className="user-bubble">
                      <p>{turn.question}</p>
                      <div className="user-meta">
                        <span>{turn.timestamp}</span>
                        <span>top_k={turn.topK}</span>
                        {turn.version && <span>v{turn.version}</span>}
                      </div>
                    </div>
                  </div>

                  <div className="assistant-row">
                    {turn.loading && (
                      <div className="assistant-card is-loading">
                        <Loader2 size={16} className="spin" />
                        <span>Retrieving chunks and verifying citations...</span>
                      </div>
                    )}

                    {!turn.loading && turn.error && (
                      <div className="assistant-card is-error">
                        <div className="response-badge-row">
                          <span className="status-badge is-error">
                            <AlertTriangle size={12} />
                            {turn.error.status > 0 ? `HTTP ${turn.error.status}` : "Network Error"}
                          </span>
                          {turn.error.requestId && (
                            <span className="req-id mono">{turn.error.requestId}</span>
                          )}
                        </div>
                        <p className="error-message">{turn.error.message}</p>
                      </div>
                    )}

                    {!turn.loading && turn.response && (
                      <div
                        className={`assistant-card${
                          turn.response.answered ? " is-answered" : " is-refused"
                        }`}
                      >
                        <div className="response-badge-row">
                          {turn.response.answered ? (
                            <span className="status-badge is-ok">
                              <CheckCircle2 size={12} />
                              Grounded Answer
                            </span>
                          ) : (
                            <span className="status-badge is-refused">
                              <ShieldAlert size={12} />
                              Refused (Unsupported)
                            </span>
                          )}
                          <div className="diag-meta">
                            {turn.latencyMs !== undefined && (
                              <span className="mono">{turn.latencyMs} ms</span>
                            )}
                            <span className="req-id mono">{turn.response.request_id}</span>
                          </div>
                        </div>

                        {turn.response.answered ? (
                          <AnswerText
                            text={turn.response.answer}
                            activeCitation={
                              highlightedSource?.turnId === turn.id
                                ? highlightedSource.index
                                : null
                            }
                            onCitationClick={(idx) => handleCitationClick(turn.id, idx)}
                          />
                        ) : (
                          <>
                            <p className="refusal-text">
                              {turn.response.refusal_reason ??
                                "I could not find an answer to that question in the indexed documentation."}
                            </p>
                            {turn.version && (
                              <div className="refusal-hint">
                                <span>Searched only v{turn.version} docs.</span>
                                <button
                                  type="button"
                                  className="retry-link-btn"
                                  disabled={submitting}
                                  onClick={() => {
                                    setSelectedVersion("");
                                    void submitQuestion(turn.question, "");
                                  }}
                                >
                                  Retry with All versions
                                </button>
                              </div>
                            )}
                          </>
                        )}

                        {turn.response.sources.length > 0 && (
                          <div className="sources-block">
                            <div className="sources-heading">
                              {turn.response.answered
                                ? `Retrieved Sources (${
                                    turn.response.sources.filter((s) => s.cited).length
                                  } cited / ${turn.response.sources.length} total)`
                                : `Suggested Pages (${turn.response.sources.length})`}
                            </div>
                            <div className="sources-grid">
                              {turn.response.sources.map((src) => (
                                <SourceCard
                                  key={`${turn.id}-${src.index}`}
                                  domId={`src-${turn.id}-${src.index}`}
                                  source={src}
                                  highlighted={
                                    highlightedSource?.turnId === turn.id &&
                                    highlightedSource.index === src.index
                                  }
                                />
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </article>
              ))}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <form className="composer-bar" onSubmit={handleSubmit}>
          <div className="composer-inner">
            <textarea
              ref={textareaRef}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question about the indexed documentation... (Enter to send)"
              rows={2}
              maxLength={500}
              disabled={submitting}
              aria-label="Ask a documentation question"
            />
            <div className="composer-actions">
              <span className={`char-count${trimmedLen > 0 && trimmedLen < 3 ? " is-warn" : ""}`}>
                {trimmedLen}/500
              </span>
              <button type="submit" className="send-btn" disabled={!canSend}>
                {submitting ? <Loader2 size={15} className="spin" /> : <Send size={15} />}
                Ask
              </button>
            </div>
          </div>
        </form>
      </main>
    </div>
  );
}
