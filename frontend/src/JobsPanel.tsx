import { useEffect, useState } from "react";
import {
  estimateRemainingMs,
  fmtElapsed,
  Job,
  JobsState,
  percent,
  STAGE_LABEL,
} from "./ingest";

interface Props {
  jobs: JobsState;
  onDismiss: (name: string) => void;
  onJumpToUpload?: () => void;
}

/**
 * Global ingest-jobs bar rendered above the tab body. Collapsed into a
 * compact strip by default; expanded to show per-job progress.
 */
export default function JobsPanel({ jobs, onDismiss, onJumpToUpload }: Props) {
  const [, force] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => force((x) => x + 1), 500);
    return () => window.clearInterval(id);
  }, []);

  const list = Object.values(jobs);
  if (list.length === 0) return null;

  const running = list.filter((j) => !j.finished);
  const running_summary =
    running.length > 0
      ? `${running.length} running · ${running
          .map((j) => summaryFor(j))
          .join(" · ")}`
      : `${list.length} finished`;

  return (
    <div className="global-jobs">
      <div className="global-jobs-head">
        <span className="gj-title">
          {running.length > 0 ? "⚙️  Ingest running" : "✅ Ingest finished"}
        </span>
        <span className="gj-sum">{running_summary}</span>
        {onJumpToUpload && (
          <button className="gj-jump" onClick={onJumpToUpload}>
            Open Upload tab
          </button>
        )}
      </div>
      <div className="global-jobs-list">
        {list.map((j) => (
          <JobRow key={j.name} job={j} onDismiss={() => onDismiss(j.name)} />
        ))}
      </div>
    </div>
  );
}

function summaryFor(j: Job): string {
  const label = STAGE_LABEL[j.stage] ?? j.stage;
  if (j.stage === "contextualizing" && j.total > 0) {
    const etaMs = estimateRemainingMs(j);
    const eta = etaMs !== null && etaMs > 0 ? ` · ETA ~${fmtElapsed(etaMs)}` : "";
    return `${label} ${j.done}/${j.total}${eta}`;
  }
  return label;
}

function JobRow({ job, onDismiss }: { job: Job; onDismiss: () => void }) {
  const pct = percent(job);
  const elapsed = fmtElapsed(Date.now() - job.startedAt);
  const etaMs = estimateRemainingMs(job);
  const label = STAGE_LABEL[job.stage] ?? job.stage;
  const detail =
    job.stage === "contextualizing" && job.total > 0
      ? `${job.done}/${job.total} chunks`
      : job.stage === "done"
        ? `${job.done || job.total} chunks`
        : "";
  return (
    <div className={`job ${job.error ? "job-err" : ""}`}>
      <div className="job-head">
        <span className="job-name" title={job.name}>
          {job.name}
        </span>
        <span className="job-meta">
          {label}
          {detail ? ` · ${detail}` : ""}
          {` · ${elapsed}`}
          {etaMs !== null && !job.finished && etaMs > 0
            ? ` · ETA ~${fmtElapsed(etaMs)}`
            : ""}
        </span>
        {job.finished && (
          <button onClick={onDismiss} title="Dismiss">
            ✕
          </button>
        )}
      </div>
      <div className="progress">
        <div
          className={`progress-bar ${job.error ? "err" : job.finished ? "ok" : ""}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      {job.error && <div className="job-err-msg">{job.error}</div>}
    </div>
  );
}
