import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ChatMsg, Source, streamChat } from "./api";

interface UIMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  error?: string;
  streaming?: boolean;
}

const newId = () => Math.random().toString(36).slice(2, 10);

export default function Chat() {
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages]);

  const chatHistory = useMemo<ChatMsg[]>(
    () =>
      messages
        .filter((m) => !m.error)
        .map((m) => ({ role: m.role, content: m.content })),
    [messages]
  );

  async function runAssistant(history: ChatMsg[]) {
    const assistantId = newId();
    setMessages((ms) => [
      ...ms,
      { id: assistantId, role: "assistant", content: "", streaming: true },
    ]);
    setBusy(true);
    const ctl = new AbortController();
    abortRef.current = ctl;
    try {
      await streamChat(history, ctl.signal, {
        onSources: (s) =>
          setMessages((ms) =>
            ms.map((m) => (m.id === assistantId ? { ...m, sources: s } : m))
          ),
        onToken: (t) =>
          setMessages((ms) =>
            ms.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + t } : m
            )
          ),
        onError: (err) =>
          setMessages((ms) =>
            ms.map((m) =>
              m.id === assistantId ? { ...m, error: err, streaming: false } : m
            )
          ),
      });
    } catch (e: any) {
      if (e?.name !== "AbortError") {
        setMessages((ms) =>
          ms.map((m) =>
            m.id === assistantId
              ? { ...m, error: String(e?.message || e), streaming: false }
              : m
          )
        );
      }
    } finally {
      setMessages((ms) =>
        ms.map((m) => (m.id === assistantId ? { ...m, streaming: false } : m))
      );
      setBusy(false);
      abortRef.current = null;
    }
  }

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    const userMsg: UIMessage = { id: newId(), role: "user", content: text };
    setMessages((ms) => [...ms, userMsg]);
    setInput("");
    const history: ChatMsg[] = [...chatHistory, { role: "user", content: text }];
    await runAssistant(history);
  }

  function beginEdit(m: UIMessage) {
    setEditingId(m.id);
    setEditDraft(m.content);
  }

  function cancelEdit() {
    setEditingId(null);
    setEditDraft("");
  }

  async function saveEdit(id: string) {
    const newContent = editDraft.trim();
    if (!newContent) return;
    // Truncate conversation to everything before this message, replace the user
    // turn, drop subsequent assistant reply, then re-run.
    let trimmed: UIMessage[] = [];
    const idx = messages.findIndex((m) => m.id === id);
    if (idx === -1) return;
    trimmed = messages.slice(0, idx);
    const updated: UIMessage = { ...messages[idx], content: newContent };
    setMessages([...trimmed, updated]);
    setEditingId(null);
    setEditDraft("");
    const history: ChatMsg[] = [
      ...trimmed
        .filter((m) => !m.error)
        .map((m) => ({ role: m.role, content: m.content }) as ChatMsg),
      { role: "user", content: newContent },
    ];
    await runAssistant(history);
  }

  function stop() {
    abortRef.current?.abort();
  }

  return (
    <div className="chat">
      <div className="messages" ref={listRef}>
        {messages.length === 0 && (
          <div className="msg">
            <div className="bubble" style={{ opacity: 0.7 }}>
              업로드한 PDF에 대해 질문하세요. Ask about the uploaded PDFs.
            </div>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            <div style={{ maxWidth: "80%" }}>
              <div className="role">{m.role === "user" ? "You" : "Assistant"}</div>
              <div className="bubble">
                {editingId === m.id ? (
                  <div className="edit-area">
                    <textarea
                      value={editDraft}
                      onChange={(e) => setEditDraft(e.target.value)}
                      autoFocus
                    />
                    <div className="actions">
                      <button onClick={() => saveEdit(m.id)}>Save &amp; regenerate</button>
                      <button onClick={cancelEdit}>Cancel</button>
                    </div>
                  </div>
                ) : m.role === "assistant" ? (
                  m.content ? (
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {m.content}
                    </ReactMarkdown>
                  ) : m.streaming ? (
                    <span className="thinking">
                      {m.sources
                        ? "생성 중 / generating"
                        : "검색 중 / retrieving sources"}
                      <span className="dots" />
                    </span>
                  ) : null
                ) : (
                  m.content
                )}
                {m.error && (
                  <div style={{ color: "var(--error)", marginTop: 6, fontSize: 13 }}>
                    Error: {m.error}
                  </div>
                )}
                {m.sources && m.sources.length > 0 && (
                  <div className="sources">
                    <details>
                      <summary>Sources ({m.sources.length})</summary>
                      <ol>
                        {m.sources.map((s, i) => (
                          <li key={i}>
                            <code>{s.file_name}</code>{" "}
                            p.{s.page_start}
                            {s.page_end !== s.page_start ? `-${s.page_end}` : ""} · score{" "}
                            {s.score?.toFixed?.(3)}
                            <div style={{ marginTop: 2, opacity: 0.8 }}>
                              {s.snippet.slice(0, 200)}…
                            </div>
                          </li>
                        ))}
                      </ol>
                    </details>
                  </div>
                )}
              </div>
              {m.role === "user" && editingId !== m.id && (
                <div className="actions">
                  <button onClick={() => beginEdit(m)} disabled={busy}>
                    Edit
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
      <div className="composer">
        <textarea
          placeholder="질문을 입력하세요... (Shift+Enter for newline)"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
          disabled={busy}
        />
        {busy ? (
          <button onClick={stop}>Stop</button>
        ) : (
          <button onClick={send} disabled={!input.trim()}>
            Send
          </button>
        )}
      </div>
    </div>
  );
}
