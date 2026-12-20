import { useEffect, useState } from "react";
import { api } from "../api";
import type { Citation, CitationDetail } from "../types";

function SourceExcerpt({ citation }: { citation: Citation }) {
  const [detail, setDetail] = useState<CitationDetail | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    api.getCitation(citation.id).then(
      (result) => { if (current) setDetail(result); },
      () => { if (current) setFailed(true); },
    );
    return () => { current = false; };
  }, [citation.id]);
  if (failed) return <p role="alert">Source unavailable. Reopen the conversation to refresh its sources.</p>;
  if (!detail) return <p role="status">Loading source…</p>;
  if (detail.status === "source_deleted" || detail.text === null) return <p>Source deleted</p>;
  const location = detail.location;
  return <div>
    <p>{location?.page ? `Page ${location.page}` : location?.line_start
      ? `Lines ${location.line_start}–${location.line_end}` : "Source passage"}</p>
    {location?.heading && <p>{location.heading}</p>}
    <pre className="source-excerpt">{detail.text}</pre>
  </div>;
}

function SourceGroup({ label, citations }: { label: string; citations: Citation[] }) {
  const [open, setOpen] = useState(false);
  return <details onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>{label}</summary>
    {open && citations.map((citation) => <SourceExcerpt key={citation.id} citation={citation} />)}
  </details>;
}

export default function CitationList({ citations }: { citations: Citation[] }) {
  const labels = [...new Set(citations.flatMap((citation) =>
    citation.status === "source_deleted" ? ["Source deleted"] : citation.filename ? [citation.filename] : [],
  ))];

  if (labels.length === 0) return null;
  return (
    <ul className="citations" aria-label="Sources" role="list">
      {labels.map((label) => <li key={label}>
        {label === "Source deleted" ? label : <SourceGroup label={label}
          citations={citations.filter((citation) => citation.status !== "source_deleted" && citation.filename === label)} />}
      </li>)}
    </ul>
  );
}
