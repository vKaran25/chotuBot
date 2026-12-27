import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import App from "./App";

const A = "a".repeat(32), B = "b".repeat(32), W = "c".repeat(32);
const summary = (id: string, title: string) => ({ id, title, created_at: "x", updated_at: "x", message_count: 0 });
const workspace = { id: W, name: `chat:${A}`, document_count: 1, created_at: "x",
  sharing: { allowed: true, updated_at: "x" } };
const doc = { id: "d".repeat(32), filename: "notes.txt", workspace_id: W, file_type: "txt",
  status: "indexed", chunk_count: 1, page_count: null, index_version: "v2", created_at: "x", updated_at: "x", size_bytes: 10 };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const done = (sid: string, content: string) => ({
  session_id: sid, request_id: "reply", message: { role: "assistant", content }, tool_activity: [], usage: {},
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => { resolve = r; });
  return { promise, resolve };
}

function backend(handler: (url: string, init?: RequestInit) => Response | Promise<Response> | undefined) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const result = handler(url, init);
    if (result) return result;
    if (url === "/api/sessions") return json({ sessions: [summary(A, "First"), summary(B, "Second")] });
    if (url === "/api/settings") return json({ provider: "demo", key_configured: false, model: "m",
      models: [{ id: "m", label: "Model" }], tracing_enabled: false });
    if (url === "/api/usage") return json({ totals: { requests: 0, total_tokens: 0, avg_latency_ms: 0 }, records: [] });
    if (url === "/api/workspaces") return json({ workspaces: [], consent_required: false });
    if (url.endsWith("/citations")) return json({ citations: {} });
    if (url === `/api/sessions/${A}`) return json({ ...summary(A, "First"), messages: [] });
    if (url === `/api/sessions/${B}`) return json({ ...summary(B, "Second"), messages: [] });
    throw new Error(`unexpected ${url}`);
  }));
}

beforeEach(() => vi.unstubAllGlobals());

it("blocks immediate send until reopened attachment lookup resolves", async () => {
  const gate = deferred<Response>();
  let lists = 0;
  backend((url) => {
    if (url === "/api/workspaces" && ++lists > 1) return gate.promise;
    if (url === `/api/documents?workspace_id=${W}`) return json({ documents: [doc] });
    if (url === "/api/chat") return json(done(A, "answer"));
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  await user.type(screen.getByLabelText("Message"), "Explain notes");
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  expect(vi.mocked(fetch).mock.calls.some(([url]) => url === "/api/chat")).toBe(false);
  gate.resolve(json({ workspaces: [workspace] }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Send" })).toBeEnabled());
  await user.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() => {
    const init = vi.mocked(fetch).mock.calls.find(([url]) => url === "/api/chat")?.[1] as RequestInit;
    expect(JSON.parse(init.body as string)).toMatchObject({ session_id: A, use_documents: true, workspace_id: W });
  });
});

it("keeps failed attachment resolution blocked until explicit retry succeeds", async () => {
  let lists = 0;
  backend((url) => {
    if (url === "/api/workspaces") {
      lists++;
      if (lists === 2) return json({ error: { code: "offline", message: "Lookup failed" } }, 503);
      return json({ workspaces: [workspace] });
    }
    if (url === `/api/documents?workspace_id=${W}`) return json({ documents: [doc] });
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not resolve attached files");
  await user.type(screen.getByLabelText("Message"), "Explain notes");
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Retry file lookup" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Send" })).toBeEnabled());
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("keeps drafts with their originating conversation", async () => {
  backend(() => undefined);
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  await user.type(screen.getByLabelText("Message"), "Alpha draft");
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  expect(screen.getByLabelText("Message")).toHaveValue("");
  await user.type(screen.getByLabelText("Message"), "Beta draft");
  await user.click(screen.getByRole("button", { name: /^First/ }));
  expect(screen.getByLabelText("Message")).toHaveValue("Alpha draft");
});

it("does not leak a pending stream or clear another conversation draft", async () => {
  const gate = deferred<void>();
  const encoder = new TextEncoder();
  let saved = false;
  const body = new ReadableStream<Uint8Array>({
    async start(controller) {
      controller.enqueue(encoder.encode(`data: ${JSON.stringify({ type: "delta", text: "PRIVATE_A_PREVIEW" })}\n\n`));
      await gate.promise;
      saved = true;
      controller.enqueue(encoder.encode(`data: ${JSON.stringify({ type: "done", response: done(A, "A final answer") })}\n\n`));
      controller.close();
    },
  });
  backend((url) => {
    if (url === "/api/chat") return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
    if (url === `/api/sessions/${A}` && saved) return json({ ...summary(A, "First"),
      messages: [{ id: 1, role: "assistant", content: "A final answer", tool_activity: [] }] });
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  await user.type(screen.getByLabelText("Message"), "Question A");
  await waitFor(() => expect(screen.getByRole("button", { name: "Send" })).toBeEnabled());
  await user.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("PRIVATE_A_PREVIEW")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  expect(screen.queryByText("PRIVATE_A_PREVIEW")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Sending…" })).not.toBeInTheDocument();
  await user.type(screen.getByLabelText("Message"), "Beta draft");
  gate.resolve();
  await waitFor(() => expect(saved).toBe(true));
  expect(screen.getByLabelText("Message")).toHaveValue("Beta draft");
  expect(screen.queryByText("A final answer")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /^First/ }));
  expect(await screen.findByText("A final answer")).toBeInTheDocument();
});

it("ignores file setup completion after leaving a new conversation", async () => {
  const gate = deferred<Response>();
  backend((url, init) => url === "/api/sessions" && init?.method === "POST" ? gate.promise : undefined);
  const user = userEvent.setup();
  render(<App />);
  await screen.findByRole("button", { name: "Add files" });
  await user.upload(screen.getByLabelText("Choose files"), new File(["notes"], "notes.txt"));
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  gate.resolve(json(summary(A, "Created")));
  await user.type(screen.getByLabelText("Message"), "Still in B");
  expect(screen.getByLabelText("Message")).toHaveValue("Still in B");
  expect(screen.queryByRole("list", { name: "Attached files" })).not.toBeInTheDocument();
  expect(vi.mocked(fetch).mock.calls.some(([url, init]) => url === "/api/documents" && init?.method === "POST")).toBe(false);
});

it("reconciles a lost final stream event without sending another chat request", async () => {
  const requestId = "e".repeat(32);
  const encoder = new TextEncoder();
  backend((url) => {
    if (url === "/api/chat") return new Response(new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(`data: ${JSON.stringify({ type: "delta", text: "preview" })}\n\n`));
        controller.close();
      },
    }), { headers: { "Content-Type": "text/event-stream", "X-Request-ID": requestId } });
    if (url === `/api/requests/${requestId}`) return json({ ...done(A, "Saved answer"), usage: null });
    if (url === `/api/sessions/${A}`) return json({ ...summary(A, "First"),
      messages: [{ id: 1, role: "assistant", content: "Saved answer", tool_activity: [] }] });
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText("Message"), "Question");
  await user.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("Saved answer")).toBeInTheDocument();
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => url === "/api/chat")).toHaveLength(1);
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => url === `/api/requests/${requestId}`)).toHaveLength(1);
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("keeps a pending upload with its chat when switching away and back", async () => {
  const gate = deferred<Response>();
  backend((url, init) => {
    if (url === "/api/workspaces") return json({ workspaces: [workspace] });
    if (url === `/api/documents?workspace_id=${W}`) return json({ documents: [] });
    if (url === "/api/documents" && init?.method === "POST") return gate.promise;
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Add files" })).toBeEnabled());
  await user.upload(screen.getByLabelText("Choose files"), new File(["notes"], "notes.txt"));
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  await user.type(screen.getByLabelText("Message"), "Beta draft");
  expect(screen.queryByText("Adding and indexing files locally…")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /^First/ }));
  await user.type(screen.getByLabelText("Message"), "Question A");
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  gate.resolve(json(doc, 201));
  await waitFor(() => expect(screen.getByRole("button", { name: "Send" })).toBeEnabled());
  expect(screen.getByRole("button", { name: "Remove notes.txt" })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  expect(screen.getByLabelText("Message")).toHaveValue("Beta draft");
  expect(screen.queryByRole("button", { name: "Remove notes.txt" })).not.toBeInTheDocument();
});

it("keeps a failed upload error in its originating chat after navigating away", async () => {
  const gate = deferred<Response>();
  backend((url, init) => {
    if (url === "/api/workspaces") return json({ workspaces: [workspace] });
    if (url === `/api/documents?workspace_id=${W}`) return json({ documents: [] });
    if (url === "/api/documents" && init?.method === "POST") return gate.promise;
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Add files" })).toBeEnabled());
  await user.upload(screen.getByLabelText("Choose files"), new File(["bad"], "broken.txt"));
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  gate.resolve(json({ error: { code: "bad_upload", message: "Synthetic upload failure" } }, 422));
  await waitFor(() => expect(screen.queryByText(/Synthetic upload failure/)).not.toBeInTheDocument());
  await user.click(screen.getByRole("button", { name: /^First/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("broken.txt: Synthetic upload failure");
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  expect(screen.queryByText(/Synthetic upload failure/)).not.toBeInTheDocument();
});

it("preserves the typed new-chat draft when adding an attachment", async () => {
  backend((url, init) => {
    if (url === "/api/sessions" && init?.method === "POST") return json(summary(A, "First"), 201);
    if (url === "/api/workspaces") return json({ workspaces: [workspace] });
    if (url === "/api/documents" && init?.method === "POST") return json(doc, 201);
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await screen.findByRole("button", { name: "Add files" });
  await user.type(screen.getByLabelText("Message"), "Please review the attached notes");
  await user.upload(screen.getByLabelText("Choose files"), new File(["notes"], "notes.txt"));
  expect(await screen.findByRole("button", { name: "Remove notes.txt" })).toBeInTheDocument();
  expect(screen.getByLabelText("Message")).toHaveValue("Please review the attached notes");
});

it("does not resurrect a deleted chat when an old upload finishes", async () => {
  const gate = deferred<Response>();
  backend((url, init) => {
    if (url === "/api/workspaces") return json({ workspaces: [workspace] });
    if (url === `/api/documents?workspace_id=${W}`) return json({ documents: [] });
    if (url === "/api/documents" && init?.method === "POST") return gate.promise;
    if (url === `/api/sessions/${A}` && init?.method === "DELETE") return new Response(null, { status: 204 });
    return undefined;
  });
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: /^First/ }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Add files" })).toBeEnabled());
  await user.upload(screen.getByLabelText("Choose files"), new File(["bad"], "broken.txt"));
  await user.click(screen.getByRole("button", { name: "Options for First" }));
  await user.click(screen.getByRole("menuitem", { name: "Delete" }));
  await user.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: /^First/ })).not.toBeInTheDocument());
  gate.resolve(json({ error: { code: "gone", message: "Deleted upload failed" } }, 404));
  await user.click(screen.getByRole("button", { name: /^Second/ }));
  expect(screen.queryByText(/Deleted upload failed/)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^First/ })).not.toBeInTheDocument();
});
