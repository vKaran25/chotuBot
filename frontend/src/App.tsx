import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { ApiError, api } from "./api";
import Composer, { AttachmentList, type AttachedFile } from "./components/Composer";
import MessageBody from "./components/MessageBody";
import ConfirmDialog from "./components/ConfirmDialog";
import SettingsPanel from "./components/SettingsPanel";
import Sidebar from "./components/Sidebar";
import ToolActivityList from "./components/ToolActivityList";
import type { AppSettings, ChatMessage, Citation, DocumentInfo, SessionSummary, UsageSummary, Workspace } from "./types";

interface UiError {
  code: string;
  message: string;
}

interface ConversationUi {
  input: string;
  pending: boolean;
  error: UiError | null;
  streamText: string;
  fileError: string | null;
  uploading: boolean;
}
const EMPTY_UI: ConversationUi = { input: "", pending: false, error: null, streamText: "", fileError: null, uploading: false };

const toUiError = (e: unknown): UiError =>
  e instanceof ApiError ? { code: e.code, message: e.message } : { code: "unknown", message: "Something went wrong." };

// Phase 2: files belong to one chat. Each chat with files uses its own workspace (docs/specs/document-chat.md, Web UI).
const chatWorkspaceName = (sessionId: string) => `chat:${sessionId}`;
const attachment = (doc: DocumentInfo): AttachedFile => {
  const coverage = doc.extraction;
  const ranges = (items: [number, number][]) =>
    items.slice(0, 10).map(([first, last]) => first === last ? String(first) : `${first}–${last}`).join(", ")
    + (items.length > 10 ? ", …" : "");
  return { key: doc.id, name: doc.filename, addedAt: doc.created_at,
    coverage: doc.file_type !== "pdf" ? undefined : !coverage ? "PDF text coverage unknown" :
      `Text: ${coverage.text_pages}/${coverage.total_pages} pages`
      + (coverage.no_text_page_ranges.length ? `; no text: ${ranges(coverage.no_text_page_ranges)}` : "")
      + (coverage.failed_page_ranges.length ? `; extraction failed: ${ranges(coverage.failed_page_ranges)}` : ""),
  };
};

async function findChatWorkspace(sessionId: string): Promise<Workspace | null> {
  const list = await api.listWorkspaces();
  if (!Array.isArray(list?.workspaces)) throw new ApiError(502, "invalid_workspace_response", "Cannot resolve attached files.");
  return list.workspaces.find((w) => w.owner_session_id === sessionId)
    ?? list.workspaces.find((w) => !w.owner_session_id && w.name === chatWorkspaceName(sessionId)) ?? null;
}

export default function App() {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draftKey, setDraftKey] = useState(0);
  const deletedChats = useRef(new Set<string>());
  const [uiByChat, setUiByChat] = useState<Record<string, ConversationUi>>({});
  const [appError, setAppError] = useState<UiError | null>(null);
  const uiKey = activeId ?? `new:${draftKey}`;
  const { input, pending, error, streamText, fileError, uploading } = uiByChat[uiKey] ?? EMPTY_UI;
  const updateUi = (patch: Partial<ConversationUi>) =>
    setUiByChat((all) => deletedChats.current.has(uiKey) ? all
      : ({ ...all, [uiKey]: { ...(all[uiKey] ?? EMPTY_UI), ...patch } }));
  const setInput = (value: string | ((current: string) => string)) =>
    setUiByChat((all) => {
      if (deletedChats.current.has(uiKey)) return all;
      const current = all[uiKey] ?? EMPTY_UI;
      return { ...all, [uiKey]: { ...current, input: typeof value === "function" ? value(current.input) : value } };
    });
  const setPending = (value: boolean) => updateUi({ pending: value });
  const setError = (value: UiError | null) => updateUi({ error: value });
  const setStreamText = (value: string) => updateUi({ streamText: value });
  const setFileError = (value: string | null) => updateUi({ fileError: value });
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [pendingDelete, setPendingDelete] = useState<SessionSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  // A known older server may omit documents; a failed lookup must not silently drop attachments.
  const [docsAvailable, setDocsAvailable] = useState(false);
  const [chatWs, setChatWs] = useState<string | null>(null);
  const [files, setFiles] = useState<AttachedFile[]>([]);
  const [fileState, setFileState] = useState<"ready" | "resolving" | "failed">("ready");
  const [sharingAllowed, setSharingAllowed] = useState(false);
  const [sharingBusy, setSharingBusy] = useState(false);
  const [cleanupPending, setCleanupPending] = useState(0);
  const [citations, setCitations] = useState<Record<string, Record<string, Citation[]>>>({});
  const loadToken = useRef(0); // ignores responses for a conversation the user already left
  const shownChat = useRef<string | null>(null); // chat whose files are on screen
  const messagesRef = useRef<HTMLDivElement>(null);
  const settingsBtnRef = useRef<HTMLButtonElement>(null);
  const restoreSettingsFocus = useRef(false);

  const closeSettings = useCallback(() => {
    restoreSettingsFocus.current = true;
    setSettingsOpen(false);
  }, []);

  useLayoutEffect(() => {
    if (!settingsOpen && restoreSettingsFocus.current) {
      restoreSettingsFocus.current = false;
      settingsBtnRef.current?.focus();
    }
  }, [settingsOpen]);

  useEffect(() => {
    if (!sidebarOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setSidebarOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sidebarOpen]);

  const refreshSessions = useCallback(async () => {
    try {
      const list = await api.listSessions();
      setSessions(list.filter((session) => !deletedChats.current.has(session.id)));
    } catch (e) {
      setAppError(toUiError(e));
    }
  }, []);

  const refreshSettingsAndUsage = useCallback(async () => {
    const [s, u] = await Promise.allSettled([api.getSettings(), api.getUsage()]);
    if (s.status === "fulfilled") setSettings(s.value);
    if (u.status === "fulfilled") setUsage(u.value);
  }, []);

  const checkDocuments = useCallback(async () => {
    try {
      const list = await api.listWorkspaces();
      setDocsAvailable(Array.isArray(list?.workspaces)); // older backend or unexpected reply: no + button
      setCleanupPending(list.pending_cleanup ?? 0);
    } catch {
      /* documents are optional; chat keeps working */
    }
  }, []);

  const loadCitations = async (sessionId: string, token: number) => {
    try {
      const map = await api.sessionCitations(sessionId);
      if (map && typeof map === "object" && token === loadToken.current && !deletedChats.current.has(sessionId)) {
        setCitations((c) => ({ ...c, [sessionId]: map }));
      }
    } catch {
      /* citations are optional */
    }
  };

  const loadChatFiles = async (sessionId: string, token: number) => {
    setFileState("resolving");
    setUiByChat((all) => {
      if (deletedChats.current.has(sessionId)) return all;
      const previous = all[sessionId] ?? EMPTY_UI;
      return { ...all, [sessionId]: { ...previous,
        fileError: previous.fileError?.startsWith("Could not resolve attached files:") ? null : previous.fileError } };
    });
    try {
      const ws = await findChatWorkspace(sessionId);
      const docs = ws ? await api.listDocuments(ws.id) : [];
      if (token !== loadToken.current || deletedChats.current.has(sessionId)) return;
      setChatWs(ws?.id ?? null);
      setSharingAllowed(ws?.sharing.allowed ?? false);
      setFiles(docs.map(attachment));
      setFileState("ready");
    } catch (e) {
      if (token !== loadToken.current) return;
      if (e instanceof ApiError && e.status === 404) {
        setDocsAvailable(false); // compatibility with a Phase 1-only server
        setFileState("ready");
      } else {
        setFileState("failed");
        setUiByChat((all) => ({ ...all, [sessionId]: {
          ...(all[sessionId] ?? EMPTY_UI), fileError: `Could not resolve attached files: ${toUiError(e).message}`,
        } }));
      }
    }
  };

  useEffect(() => {
    void refreshSessions();
    void refreshSettingsAndUsage();
    void checkDocuments();
  }, [refreshSessions, refreshSettingsAndUsage, checkDocuments]);

  useEffect(() => {
    const log = messagesRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages, pending, streamText, files]);

  const clearChatFiles = () => {
    setChatWs(null);
    setFiles([]);
    setSharingAllowed(false);
    setSharingBusy(false);
    setFileState("ready");
  };

  const selectSession = async (id: string) => {
    if (deletedChats.current.has(id)) return;
    const token = ++loadToken.current;
    setSidebarOpen(false);
    setAppError(null);
    setError(null);
    setActiveId(id);
    setMessages([]);
    shownChat.current = id;
    clearChatFiles();
    const attachments = loadChatFiles(id, token);
    try {
      const detail = await api.getSession(id);
      if (token !== loadToken.current) return;
      setActiveId(id);
      setMessages(detail.messages);
      shownChat.current = id;
      void loadCitations(id, token);
      await attachments;
    } catch (e) {
      if (token === loadToken.current) setUiByChat((all) => ({
        ...all, [id]: { ...(all[id] ?? EMPTY_UI), error: toUiError(e) },
      }));
    }
  };

  const newChat = () => {
    loadToken.current++;
    setActiveId(null);
    setDraftKey((key) => key + 1);
    setMessages([]);
    setError(null);
    setAppError(null);
    setSidebarOpen(false);
    shownChat.current = null;
    clearChatFiles();
  };

  const send = async () => {
    const text = input.trim();
    if (!text || pending || uploading || fileState !== "ready" || files.some((file) => file.uploading)) return;
    const token = ++loadToken.current;
    const sentIn = activeId;
    const here = () => sentIn ? shownChat.current === sentIn : token === loadToken.current;
    // A chat with files answers from them; a chat without files is plain Phase 1 chat.
    const documents = chatWs && files.some((f) => !f.uploading) ? { workspaceId: chatWs } : undefined;
    setError(null);
    setPending(true);
    setStreamText("");
    const sentAt = new Date();
    setMessages((m) => [...m, {
      id: `local-${sentAt.getTime()}`, role: "user", content: text, tool_activity: [], created_at: sentAt.toISOString(),
    }]);
    setInput("");
    let res;
    let streamed = false;
    try {
      res = await api.chat(text, sentIn, documents, (soFar) => {
        streamed = streamed || soFar.length > 0;
        setStreamText(soFar);
      });
    } catch (e) {
      setPending(false);
      setStreamText("");
      void refreshSettingsAndUsage();
      if (!here()) return;
      if (e instanceof ApiError && e.code === "completion_unknown") {
        // Keep the provisional question, not a ready-to-resend draft, until history confirms the outcome.
        setError(toUiError(e));
        void refreshSessions();
        return;
      }
      // Failed requests are not saved server-side, so roll back the optimistic message and restore the
      // draft (only if the owner has not typed something new meanwhile).
      setMessages((m) => m.slice(0, -1));
      setInput((cur) => (cur === "" ? text : cur));
      setError(toUiError(e));
      return;
    }
    // The exchange is saved now. A failure below must never roll it back or invite a duplicate resend.
    setPending(false);
    setStreamText("");
    void refreshSettingsAndUsage();
    void refreshSessions();
    const cited = res.citations;
    if (deletedChats.current.has(res.session_id)) return;
    if (cited?.length) setCitations((c) => ({ ...c,
      [res.session_id]: { ...c[res.session_id], [res.request_id]: cited } }));
    if (!here()) return; // user switched conversations meanwhile; it is saved and listed
    if (streamed) {
      // Keep the streamed answer on screen (as the final, cleaned-up text) until the saved chat reloads.
      const final = res;
      setMessages((m) => [...m, { id: `local-a-${Date.now()}`, role: "assistant", content: final.message.content,
                                   tool_activity: final.tool_activity, request_id: final.request_id }]);
    }
    setActiveId(res.session_id);
    shownChat.current = res.session_id;
    try {
      const detail = await api.getSession(res.session_id);
      if (here()) setMessages(detail.messages);
    } catch (e) {
      if (here()) {
        const u = toUiError(e);
        setUiByChat((all) => ({ ...all, [res.session_id]: { ...(all[res.session_id] ?? EMPTY_UI),
          error: { code: u.code, message: `Your message was sent and saved, but reloading it failed: ${u.message} Reopen it from the sidebar.` },
        } }));
      }
    }
  };

  // Upload grants local indexing only. Cloud disclosure requires the separate explicit control below.
  const addFiles = async (chosen: File[]) => {
    if (fileState !== "ready" || uploading) return;
    const token = loadToken.current;
    setFileError(null);
    setFileState("resolving");
    updateUi({ uploading: true, fileError: null });
    let sid = activeId;
    let ws = chatWs;
    const finishUpload = () => setUiByChat((all) => {
      if (sid && deletedChats.current.has(sid)) return all;
      const next = { ...all };
      if (next[uiKey]) next[uiKey] = { ...next[uiKey], uploading: false };
      if (sid && next[sid]) next[sid] = { ...next[sid], uploading: false };
      return next;
    });
    const fileFailure = (message: string) => setUiByChat((all) => {
      const key = sid ?? uiKey;
      if (deletedChats.current.has(key)) return all;
      return { ...all, [key]: { ...(all[key] ?? EMPTY_UI), fileError: message } };
    });
    try {
      if (!sid) {
        sid = (await api.createSession()).id;
        if (token !== loadToken.current) {
          void refreshSessions();
          finishUpload();
          return;
        }
        loadToken.current++;
        setActiveId(sid);
        shownChat.current = sid;
        setUiByChat((all) => {
          const next = { ...all, [sid!]: { ...(all[uiKey] ?? EMPTY_UI), uploading: true } };
          delete next[uiKey];
          return next;
        });
        void refreshSessions();
      }
      if (!ws) {
        const scope = await findChatWorkspace(sid) ?? await api.createWorkspace(chatWorkspaceName(sid), sid);
        ws = scope.id;
        if (shownChat.current === sid) {
          setChatWs(ws);
          setSharingAllowed(scope.sharing.allowed);
        }
      }
    } catch (e) {
      fileFailure(toUiError(e).message);
      if (token === loadToken.current || shownChat.current === sid) {
        setFileState("failed");
      }
      finishUpload();
      return;
    }
    const failures: string[] = [];
    for (const [i, file] of chosen.entries()) {
      if (deletedChats.current.has(sid)) break;
      const key = `adding-${Date.now()}-${i}`;
      const here = () => shownChat.current === sid;
      if (here()) setFiles((f) => [...f, { key, name: file.name, uploading: true }]);
      try {
        const d = await api.uploadDocument(ws, file);
        if (here()) setFiles((f) => {
          const added = attachment(d);
          return f.some((x) => x.key === key) ? f.map((x) => x.key === key ? added : x)
            : f.some((x) => x.key === d.id) ? f : [...f, added];
        });
      } catch (e) {
        if (here()) setFiles((f) => f.filter((x) => x.key !== key));
        failures.push(`${file.name}: ${toUiError(e).message}`);
        fileFailure(failures.join("; "));
      }
    }
    if (shownChat.current === sid) setFileState("ready");
    finishUpload();
  };

  const toggleSharing = async () => {
    if (!chatWs || sharingBusy) return;
    const sid = shownChat.current;
    const workspaceId = chatWs;
    setSharingBusy(true);
    setFileError(null);
    try {
      const scope = await api.setConsent(workspaceId, !sharingAllowed);
      if (shownChat.current === sid) setSharingAllowed(scope.sharing.allowed);
    } catch (e) {
      setFileError(toUiError(e).message);
    } finally {
      if (shownChat.current === sid) setSharingBusy(false);
    }
  };

  const removeFile = async (key: string) => {
    if (!chatWs) return;
    const sid = shownChat.current;
    setFileError(null);
    try {
      await api.deleteDocument(chatWs, key);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) {
        if (shownChat.current === sid) setFileError(toUiError(e).message);
        return;
      }
    }
    if (shownChat.current === sid) setFiles((f) => f.filter((x) => x.key !== key));
    void checkDocuments();
  };

  const confirmDelete = async () => {
    if (!pendingDelete || deleting) return;
    const target = pendingDelete;
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteSession(target.id);
    } catch (e) {
      // 404 means it is already gone, which is the outcome the owner wanted.
      if (!(e instanceof ApiError && e.status === 404)) {
        setDeleteError(toUiError(e).message);
        setDeleting(false);
        return;
      }
    }
    deletedChats.current.add(target.id);
    if (target.id === shownChat.current) newChat();
    setUiByChat((all) => {
      const next = { ...all };
      delete next[target.id];
      return next;
    });
    setCitations((all) => {
      const next = { ...all };
      delete next[target.id];
      return next;
    });
    setSessions((list) => list.filter((s) => s.id !== target.id));
    setPendingDelete(null);
    setDeleting(false);
    void refreshSessions();
    void refreshSettingsAndUsage();
    void checkDocuments();
  };

  const cancelDelete = () => {
    if (deleting) return;
    setPendingDelete(null);
    setDeleteError(null);
  };

  const saveSettings = async (body: { model: string }) => {
    try {
      setSettings(await api.putSettings(body));
      setUsage(await api.getUsage());
      return null;
    } catch (e) {
      return toUiError(e).message;
    }
  };

  const overlay = settingsOpen || pendingDelete !== null;
  const draftFiles: AttachedFile[] = [];
  const messageFiles = new Map<ChatMessage["id"], AttachedFile[]>();
  // A file belongs in the transcript with the first message sent after it was added.
  for (const file of files) {
    const addedAt = Date.parse(file.addedAt ?? "");
    const message = messages.find((m) => m.role === "user" && Date.parse(m.created_at ?? "") >= addedAt);
    if (!message) {
      draftFiles.push(file);
    } else {
      const attachments = messageFiles.get(message.id);
      if (attachments) attachments.push(file);
      else messageFiles.set(message.id, [file]);
    }
  }

  return (
    <div className="app">
      <Sidebar
        inert={overlay}
        sessions={sessions}
        activeId={activeId}
        open={sidebarOpen}
        onSelect={(id) => void selectSession(id)}
        onNew={newChat}
        onClose={() => setSidebarOpen(false)}
        onRequestDelete={(s) => {
          setDeleteError(null);
          setPendingDelete(s);
        }}
      />
      <main className="chat" inert={overlay}>
        <header className="chat-head">
          <button type="button" className="menu" onClick={() => setSidebarOpen(true)} aria-label="Open conversations">
            ☰
          </button>
          <span className="chat-title">{sessions.find((s) => s.id === activeId)?.title ?? "New conversation"}</span>
          <button
            type="button"
            className="ghost"
            ref={settingsBtnRef}
            onClick={() => {
              setSettingsOpen(true);
              void refreshSettingsAndUsage();
            }}
          >
            Settings
          </button>
        </header>

        {settings && !settings.key_configured && settings.provider !== "demo" && (
          <p className="notice" role="status">
            No API key is configured on the backend. Add <code>{settings.key_env_var}</code> to <code>.env</code> and restart.
          </p>
        )}

        <div className="messages" ref={messagesRef} role="log" aria-live="polite" aria-label="Conversation">
          <div className="thread">
            {messages.length === 0 && !pending && (
              <div className="empty">
                <p className="empty-title">How can I help?</p>
                <p className="muted">Try “What is the status of atlas?” or “Search my notes for budget”.</p>
              </div>
            )}
            {messages.map((m) => (
              <article key={m.id} className={`msg ${m.role}`}>
                <h2 className="sr-only">{m.role === "user" ? "You" : "Assistant"}</h2>
                <AttachmentList files={messageFiles.get(m.id)} onRemoveFile={(key) => void removeFile(key)} />
                {m.role === "assistant" ? (
                  <MessageBody text={m.content} citations={activeId && m.request_id ? citations[activeId]?.[m.request_id] : undefined} />
                ) : (
                  <p className="msg-text">{m.content}</p>
                )}
                <ToolActivityList activity={m.tool_activity} />
              </article>
            ))}
            {pending &&
              (streamText ? (
                <article className="msg assistant streaming" aria-busy="true">
                  <h2 className="sr-only">Assistant</h2>
                  <MessageBody text={streamText} />
                </article>
              ) : (
                <p className="muted thinking" role="status">
                  Thinking…
                </p>
              ))}
          </div>
        </div>

        <div className="dock">
          {fileError && (
            <p className="error" role="alert">
              {fileError}
            </p>
          )}
          {error && (
            <p className="error" role="alert">
              {error.message} <span className="muted">({error.code})</span>
            </p>
          )}
          {appError && <p className="error" role="alert">{appError.message}</p>}
          {cleanupPending > 0 && <p className="notice" role="status">
            {cleanupPending} local file cleanup operation(s) pending. Restart retries cleanup; deleted sources are not searchable.
          </p>}
          {uploading ? <p className="notice" role="status">Adding and indexing files locally…</p>
            : fileState === "resolving" && <p className="notice" role="status">Resolving attached files…</p>}
          {fileState === "failed" && activeId && (
            <button type="button" onClick={() => void loadChatFiles(activeId, loadToken.current)}>Retry file lookup</button>
          )}

          <Composer
            value={input}
            pending={pending}
            blocked={fileState !== "ready" || uploading}
            onChange={setInput}
            onSend={() => void send()}
            files={draftFiles}
            onAddFiles={docsAvailable ? (f) => void addFiles(f) : undefined}
            onRemoveFile={(key) => void removeFile(key)}
          />
        </div>
      </main>

      {pendingDelete && (
        <ConfirmDialog
          title="Delete this chat?"
          message={`Are you sure you want to delete “${pendingDelete.title}”? It will be permanently removed from your history and from the assistant's memory of this conversation. This can't be undone.`}
          confirmLabel="Delete"
          busy={deleting}
          error={deleteError}
          onConfirm={() => void confirmDelete()}
          onCancel={cancelDelete}
        />
      )}

      {settingsOpen && (
        <>
          <div className="scrim show" onClick={closeSettings} aria-hidden="true" />
          <SettingsPanel settings={settings} usage={usage} onClose={closeSettings} onSave={saveSettings}
            sharing={chatWs ? { allowed: sharingAllowed, busy: sharingBusy, onToggle: toggleSharing } : undefined} />
        </>
      )}
    </div>
  );
}
