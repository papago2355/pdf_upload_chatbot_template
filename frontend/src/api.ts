export type Role = "user" | "assistant" | "system";

export interface ChatMsg {
  role: Role;
  content: string;
}

export interface Source {
  file_name: string;
  page_start: number;
  page_end: number;
  ordinal: number;
  score: number;
  snippet: string;
}

export interface StreamCallbacks {
  onSources?: (s: Source[]) => void;
  onToken?: (t: string) => void;
  onError?: (msg: string) => void;
  onDone?: () => void;
}

/**
 * Streams a chat reply. Parses SSE-style frames produced by the backend:
 * "event: <name>\ndata: <json>\n\n"
 */
export async function streamChat(
  messages: ChatMsg[],
  signal: AbortSignal,
  cb: StreamCallbacks
): Promise<void> {
  const res = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
    signal,
  });
  if (!res.ok || !res.body) {
    const txt = await res.text().catch(() => "");
    cb.onError?.(`HTTP ${res.status}: ${txt || res.statusText}`);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buf = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) !== -1) {
      const frame = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const lines = frame.split("\n");
      let ev = "message";
      let data = "";
      for (const ln of lines) {
        if (ln.startsWith("event:")) ev = ln.slice(6).trim();
        else if (ln.startsWith("data:")) data += ln.slice(5).trimStart();
      }
      if (!data) continue;
      try {
        const obj = JSON.parse(data);
        if (ev === "sources") cb.onSources?.(obj.sources || []);
        else if (ev === "token") cb.onToken?.(obj.t || "");
        else if (ev === "error") cb.onError?.(obj.error || "unknown error");
        else if (ev === "done") cb.onDone?.();
      } catch {
        // ignore malformed frame
      }
    }
  }
  cb.onDone?.();
}

export async function uploadPdf(file: File): Promise<{ file_name: string; chunks: number }> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch("/api/upload", { method: "POST", body: fd });
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  return res.json();
}

export interface IngestProgress {
  stage: string;
  data: Record<string, any>;
}

export interface StreamUploadCallbacks {
  onProgress?: (p: IngestProgress) => void;
  onError?: (msg: string) => void;
  onDone?: (result: Record<string, any>) => void;
}

export async function uploadPdfStream(
  file: File,
  signal: AbortSignal,
  cb: StreamUploadCallbacks
): Promise<void> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch("/api/upload/stream", { method: "POST", body: fd, signal });
  if (!res.ok || !res.body) {
    cb.onError?.(`HTTP ${res.status}: ${(await res.text().catch(() => "")) || res.statusText}`);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buf = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) !== -1) {
      const frame = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const lines = frame.split("\n");
      let ev = "message";
      let data = "";
      for (const ln of lines) {
        if (ln.startsWith("event:")) ev = ln.slice(6).trim();
        else if (ln.startsWith("data:")) data += ln.slice(5).trimStart();
      }
      if (!data) continue;
      let obj: any = {};
      try {
        obj = JSON.parse(data);
      } catch {
        continue;
      }
      if (ev === "error") {
        cb.onError?.(obj.error || "unknown error");
      } else if (ev === "done") {
        cb.onDone?.(obj);
      } else {
        cb.onProgress?.({ stage: ev, data: obj });
      }
    }
  }
}

export async function listFiles(): Promise<{ file_name: string; chunks: number }[]> {
  const res = await fetch("/api/files");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const j = await res.json();
  return j.files || [];
}

export async function deleteFile(name: string): Promise<void> {
  const res = await fetch(`/api/files/${encodeURIComponent(name)}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}

export async function getHealth(): Promise<any> {
  const res = await fetch("/api/health");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}
