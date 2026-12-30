import { ExternalLink, FileText, CheckCircle2 } from "lucide-react";
import type { SourceItem } from "../types";

interface SourceCardProps {
  source: SourceItem;
  highlighted: boolean;
  domId: string;
}

export function SourceCard({ source, highlighted, domId }: SourceCardProps) {
  const scorePct = Math.max(0, Math.min(100, Math.round(source.score * 100)));

  return (
    <a
      id={domId}
      href={source.url}
      target="_blank"
      rel="noreferrer"
      className={`source-card${source.cited ? " is-cited" : ""}${
        highlighted ? " is-highlighted" : ""
      }`}
    >
      <div className="source-card-top">
        <div className="source-card-title-row">
          <span className={`source-index${source.cited ? " is-cited" : ""}`}>[{source.index}]</span>
          <FileText size={13} className="muted-icon" />
          <span className="source-title">{source.title}</span>
          <span className="version-tag">v{source.version}</span>
        </div>
        <div className="source-card-badges">
          {source.cited && (
            <span className="cited-badge">
              <CheckCircle2 size={11} />
              Cited
            </span>
          )}
          <ExternalLink size={12} className="muted-icon" />
        </div>
      </div>

      <div className="source-section">{source.section}</div>

      <div className="source-score-row">
        <div className="score-track" aria-hidden="true">
          <div className="score-fill" style={{ width: `${scorePct}%` }} />
        </div>
        <span className="score-label">score {source.score.toFixed(2)}</span>
      </div>
    </a>
  );
}
