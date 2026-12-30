import { Fragment } from "react";

interface AnswerTextProps {
  text: string;
  activeCitation: number | null;
  onCitationClick: (index: number) => void;
}

const CITATION_SPLIT_RE = /(\[\d+\])/g;
const CITATION_NUM_RE = /^\[(\d+)\]$/;

export function AnswerText({ text, activeCitation, onCitationClick }: AnswerTextProps) {
  const parts = text.split(CITATION_SPLIT_RE);

  return (
    <div className="answer-prose">
      {parts.map((part, idx) => {
        const match = CITATION_NUM_RE.exec(part);
        if (match) {
          const num = Number(match[1]);
          const isActive = activeCitation === num;
          return (
            <button
              key={`${idx}-${num}`}
              type="button"
              className={`citation-pill${isActive ? " is-active" : ""}`}
              onClick={() => onCitationClick(num)}
              title={`Jump to source [${num}]`}
            >
              [{num}]
            </button>
          );
        }
        return <Fragment key={idx}>{part}</Fragment>;
      })}
    </div>
  );
}
