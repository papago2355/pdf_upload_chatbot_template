/**
 * Shared ingest state + action, lifted out of Upload.tsx so jobs persist
 * across tab switches. App owns the Jobs record; any component (Upload,
 * global banner) can read it via props.
 */
import { IngestProgress, uploadPdfStream } from "./api";

export interface Job {
  name: string;
  stage: string;
  done: number;
  total: number;
  startedAt: number;
  ctxStartedAt?: number;
  error?: string;
  finished?: boolean;
}

export const STAGE_LABEL: Record<string, string> = {
  parsing: "Parsing PDF",
  chunking: "Chunking",
  contextualizing: "Generating context (LLM)",
  embedding: "Embedding (BGE-M3)",
  indexing: "Indexing in Milvus",
  done: "Done",
  error: "Error",
};

export function applyProgress(job: Job, p: IngestProgress): Job {
  const next: Job = { ...job, stage: p.stage };
  if (typeof p.data.done === "number") next.done = p.data.done;
  if (typeof p.data.total === "number") next.total = p.data.total;
  if (p.stage === "contextualizing" && !job.ctxStartedAt) {
    next.ctxStartedAt = Date.now();
  }
  return next;
}

export function percent(job: Job): number {
  if (job.finished && !job.error) return 100;
  const stageWeights: Record<string, [number, number]> = {
    parsing: [0, 2],
    chunking: [2, 5],
    contextualizing: [5, 80],
    embedding: [80, 92],
    indexing: [92, 99],
    done: [100, 100],
  };
  const [lo, hi] = stageWeights[job.stage] ?? [0, 100];
  if (job.stage === "contextualizing" && job.total > 0) {
    return lo + ((hi - lo) * job.done) / job.total;
  }
  return lo;
}

/**
 * ETA for a running ingest. Contextualization dominates wall-clock; we
 * project from avg-per-chunk since the stage began, plus a small embed/index
 * tail. Returns null until we have at least one finished chunk.
 */
export function estimateRemainingMs(job: Job): number | null {
  if (job.finished) return 0;
  if (
    job.stage === "contextualizing" &&
    job.ctxStartedAt &&
    job.done > 0 &&
    job.total > 0
  ) {
    const elapsed = Date.now() - job.ctxStartedAt;
    const perChunk = elapsed / job.done;
    const remainingChunks = Math.max(0, job.total - job.done);
    const tail = 5000;
    return Math.round(remainingChunks * perChunk + tail);
  }
  if (job.stage === "embedding" || job.stage === "indexing") return 5000;
  return null;
}

export function fmtElapsed(ms: number): string {
  const s = Math.floor(ms / 1000);
  if (s < 60) return `${s}s`;
  return `${Math.floor(s / 60)}m ${s % 60}s`;
}

export type JobsState = Record<string, Job>;
export type SetJobs = (u: (j: JobsState) => JobsState) => void;

/**
 * Drive one ingest. Mutates jobs via setJobs. The returned promise resolves
 * when the stream ends — callers can await it to refresh the file list.
 */
export async function runIngest(
  f: File,
  setJobs: SetJobs,
  onFinished?: () => void | Promise<void>,
): Promise<void> {
  const name = f.name;
  setJobs((j) => ({
    ...j,
    [name]: {
      name,
      stage: "parsing",
      done: 0,
      total: 0,
      startedAt: Date.now(),
    },
  }));
  const ctl = new AbortController();
  try {
    await uploadPdfStream(f, ctl.signal, {
      onProgress: (p) =>
        setJobs((j) =>
          j[name] ? { ...j, [name]: applyProgress(j[name], p) } : j,
        ),
      onError: (err) =>
        setJobs((j) =>
          j[name]
            ? {
                ...j,
                [name]: { ...j[name], stage: "error", error: err, finished: true },
              }
            : j,
        ),
      onDone: (result) =>
        setJobs((j) =>
          j[name]
            ? {
                ...j,
                [name]: {
                  ...j[name],
                  stage: "done",
                  done: result.chunks ?? j[name].done,
                  total: result.chunks ?? j[name].total,
                  finished: true,
                },
              }
            : j,
        ),
    });
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : String(e);
    setJobs((j) =>
      j[name]
        ? {
            ...j,
            [name]: { ...j[name], stage: "error", error: msg, finished: true },
          }
        : j,
    );
  } finally {
    if (onFinished) await onFinished();
  }
}
