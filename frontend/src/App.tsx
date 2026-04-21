import { useCallback, useEffect, useState } from "react";
import Chat from "./Chat";
import FilesPanel from "./FilesPanel";
import JobsPanel from "./JobsPanel";
import Upload from "./Upload";
import { getHealth } from "./api";
import { JobsState, runIngest } from "./ingest";

type Tab = "chat" | "upload";

export default function App() {
  const [tab, setTab] = useState<Tab>("chat");
  const [health, setHealth] = useState<{ ok: boolean; model?: string } | null>(null);
  const [jobs, setJobs] = useState<JobsState>({});
  const [filesVersion, setFilesVersion] = useState(0);

  useEffect(() => {
    let stop = false;
    const tick = async () => {
      try {
        const h = await getHealth();
        if (!stop) setHealth({ ok: !!h.ok, model: h.llm_model });
      } catch {
        if (!stop) setHealth({ ok: false });
      }
    };
    tick();
    const id = setInterval(tick, 15000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, []);

  const ingest = useCallback((f: File) => {
    void runIngest(f, setJobs, async () => {
      setFilesVersion((v) => v + 1);
    });
  }, []);

  const dismissJob = useCallback((name: string) => {
    setJobs((j) => {
      const cp = { ...j };
      delete cp[name];
      return cp;
    });
  }, []);

  const runningCount = Object.values(jobs).filter((j) => !j.finished).length;

  return (
    <div className="app">
      <div className="tabs">
        <button
          className={`tab ${tab === "chat" ? "active" : ""}`}
          onClick={() => setTab("chat")}
        >
          💬 Chat
        </button>
        <button
          className={`tab ${tab === "upload" ? "active" : ""}`}
          onClick={() => setTab("upload")}
        >
          📄 Upload
          {runningCount > 0 && (
            <span className="tab-badge" title={`${runningCount} ingest job(s) running`}>
              {runningCount}
            </span>
          )}
        </button>
        <div className="spacer" />
        <div className="health">
          {health == null ? (
            "…"
          ) : health.ok ? (
            <>
              <span className="ok">● online</span>
              {health.model ? ` · ${health.model}` : ""}
            </>
          ) : (
            <span className="bad">● backend offline</span>
          )}
        </div>
      </div>
      <JobsPanel
        jobs={jobs}
        onDismiss={dismissJob}
        onJumpToUpload={tab === "upload" ? undefined : () => setTab("upload")}
      />
      <div className="body">
        {tab === "chat" ? (
          <>
            <FilesPanel refreshKey={filesVersion} />
            <Chat />
          </>
        ) : (
          <Upload jobs={jobs} onIngest={ingest} refreshKey={filesVersion} />
        )}
      </div>
    </div>
  );
}
