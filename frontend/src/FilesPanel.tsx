import { useCallback, useEffect, useState } from "react";
import { deleteFile, listFiles } from "./api";

interface FileRow {
  file_name: string;
  chunks: number;
}

interface Props {
  refreshKey?: number;
}

export default function FilesPanel({ refreshKey }: Props) {
  const [rows, setRows] = useState<FileRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setRows(await listFiles());
      setErr(null);
    } catch (e: any) {
      setErr(e?.message || String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh, refreshKey]);

  async function onDelete(name: string) {
    if (!confirm(`Delete ${name}?`)) return;
    try {
      await deleteFile(name);
      await refresh();
    } catch (e: any) {
      setErr(e?.message || String(e));
    }
  }

  return (
    <aside className="files-panel">
      <div className="files-head">
        <span>📚 Knowledge base</span>
        <button onClick={refresh} title="Refresh">↻</button>
      </div>
      {err && <div className="files-err">{err}</div>}
      {rows.length === 0 ? (
        <div className="files-empty">
          {loading ? "Loading…" : "No PDFs ingested. Use the Upload tab."}
        </div>
      ) : (
        <ul className="files-ul">
          {rows.map((r) => (
            <li key={r.file_name}>
              <div className="fname" title={r.file_name}>{r.file_name}</div>
              <div className="fmeta">{r.chunks} chunks</div>
              <button onClick={() => onDelete(r.file_name)} title="Delete">✕</button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
