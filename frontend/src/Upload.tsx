import { useCallback, useEffect, useState } from "react";
import { deleteFile, listFiles } from "./api";
import { JobsState } from "./ingest";

interface FileRow {
  file_name: string;
  chunks: number;
}

interface UploadProps {
  jobs: JobsState;
  onIngest: (f: File) => void;
  refreshKey?: number;
}

export default function Upload({ jobs, onIngest, refreshKey }: UploadProps) {
  const [rows, setRows] = useState<FileRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [hover, setHover] = useState(false);
  const [status, setStatus] = useState<{ msg: string; err?: boolean } | null>(null);

  const refresh = useCallback(async () => {
    try {
      setRows(await listFiles());
    } catch (e: any) {
      setStatus({ msg: `load failed: ${e.message}`, err: true });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh, refreshKey]);

  function handleFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    for (const f of Array.from(files)) {
      if (!f.name.toLowerCase().endsWith(".pdf")) {
        setStatus({ msg: `skip: ${f.name} (not a PDF)`, err: true });
        continue;
      }
      onIngest(f);
    }
  }

  async function onDelete(name: string) {
    if (!confirm(`Delete ${name}?`)) return;
    try {
      await deleteFile(name);
      await refresh();
      setStatus({ msg: `deleted ${name}` });
    } catch (e: any) {
      setStatus({ msg: `delete failed: ${e.message}`, err: true });
    }
  }

  const busy = Object.values(jobs).some((j) => !j.finished);

  return (
    <div className="upload">
      <h2>Upload PDFs</h2>
      <label
        className={`drop ${hover ? "hover" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setHover(true);
        }}
        onDragLeave={() => setHover(false)}
        onDrop={(e) => {
          e.preventDefault();
          setHover(false);
          handleFiles(e.dataTransfer.files);
        }}
      >
        <div>
          {busy
            ? "Processing in progress — you can still add more PDFs."
            : "Drop PDF here or click to select (한국어 PDF 지원)"}
        </div>
        <input
          type="file"
          accept="application/pdf"
          multiple
          style={{ display: "none" }}
          onChange={(e) => handleFiles(e.target.files)}
        />
      </label>
      {status && (
        <div className={`status ${status.err ? "err" : ""}`}>{status.msg}</div>
      )}

      <div className="file-list">
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Chunks</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={3} style={{ textAlign: "center", opacity: 0.6 }}>
                  {loading ? "Loading…" : "No files ingested yet."}
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <tr key={r.file_name}>
                <td>{r.file_name}</td>
                <td>{r.chunks}</td>
                <td style={{ textAlign: "right" }}>
                  <button onClick={() => onDelete(r.file_name)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
