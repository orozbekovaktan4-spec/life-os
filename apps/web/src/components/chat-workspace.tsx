"use client";

import * as React from "react";
import { AlertCircle, ArrowUp, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient, type CaptureItem, type ChatAnswerResponse, type ChatCitation, type ChatSessionDetail, type ChatSessionItem } from "@/lib/api-client";

interface MessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  captureId?: string;
  captureStatus?: string;
  citations?: ChatCitation[];
  provider?: string;
}

export interface ChatWorkspaceProps {
  initialMessages?: MessageItem[];
  onCreateCapture?: (content: string, key: string) => Promise<CaptureItem>;
  onPollCapture?: (id: string) => Promise<CaptureItem>;
  loadLatestSession?: () => Promise<ChatSessionDetail | null>;
  onCreateSession?: () => Promise<ChatSessionItem>;
  onAskQuestion?: (sessionId: string, content: string) => Promise<ChatAnswerResponse>;
}

const welcome: MessageItem[] = [{ id: "welcome", role: "assistant", content: "Ask about saved memories, or switch to Capture to save a thought.", timestamp: "System" }];
const createCapture = (raw_content: string, idempotency_key: string) => apiClient.createCapture({ source_type: "text", raw_content, idempotency_key });
const pollCapture = (id: string) => apiClient.getCapture(id);
const loadLatestSession = async () => {
  const list = await apiClient.listChatSessions();
  return list.items.length ? apiClient.getChatSession(list.items[0].id) : null;
};
const createSession = () => apiClient.createChatSession();
const askQuestion = (id: string, content: string) => apiClient.askQuestion(id, content);

export function ChatWorkspace({ initialMessages = welcome, onCreateCapture = createCapture,
  onPollCapture = pollCapture, loadLatestSession: loadSession = loadLatestSession,
  onCreateSession = createSession, onAskQuestion = askQuestion }: ChatWorkspaceProps) {
  const [mode, setMode] = React.useState<"ask" | "capture">("ask");
  const [sessionId, setSessionId] = React.useState<string | null>(null);
  const [messages, setMessages] = React.useState<MessageItem[]>(initialMessages);
  const [draft, setDraft] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let active = true;
    loadSession().then((session) => {
      if (!active || !session) return;
      setSessionId(session.id);
      setMessages(session.messages.map((m) => ({ id: m.id, role: m.role, content: m.content,
        timestamp: new Date(m.created_at).toLocaleString(),
        citations: Array.isArray(m.metadata_json.citations) ? m.metadata_json.citations as ChatCitation[] : undefined,
        provider: typeof m.metadata_json.provider === "string" ? m.metadata_json.provider : undefined })));
    }).catch(() => { if (active) setError("Could not load conversation history."); });
    return () => { active = false; };
  }, [loadSession]);

  React.useEffect(() => {
    const pending = messages.filter((m) => m.captureId && ["pending", "processing"].includes(m.captureStatus ?? ""));
    if (!pending.length) return;
    const timer = setInterval(() => pending.forEach((m) => {
      if (!m.captureId) return;
      onPollCapture(m.captureId).then((capture) => setMessages((previous) => previous.map((item) => item.id === m.id
        ? { ...item, captureStatus: capture.status, content: capture.status === "processed"
          ? "Saved and processed into structured memory." : capture.status === "failed"
            ? `Saved to Inbox, but processing failed: ${capture.error_message ?? "Unknown error"}` : item.content }
        : item))).catch(() => { /* Transient polling failure keeps the saved status. */ });
    }), 1500);
    return () => clearInterval(timer);
  }, [messages, onPollCapture]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || busy) return;
    const optimisticId = crypto.randomUUID();
    setDraft(""); setError(null); setBusy(true);
    setMessages((previous) => [...previous, { id: optimisticId, role: "user", content, timestamp: "Just now" }]);
    try {
      if (mode === "capture") {
        const capture = await onCreateCapture(content, crypto.randomUUID());
        setMessages((previous) => [...previous, { id: `capture-${capture.id}`, role: "assistant",
          content: capture.status === "processed" ? "Saved and processed into structured memory." : "Saved to Inbox. Queued for memory extraction…",
          timestamp: "Just now", captureId: capture.id, captureStatus: capture.status }]);
      } else {
        const id = sessionId ?? (await onCreateSession()).id;
        setSessionId(id);
        const answer = await onAskQuestion(id, content);
        setMessages((previous) => [...previous.filter((m) => m.id !== optimisticId),
          { id: answer.user_message.id, role: "user", content: answer.user_message.content, timestamp: "Just now" },
          { id: answer.assistant_message.id, role: "assistant", content: answer.assistant_message.content,
            timestamp: "Just now", citations: answer.citations, provider: answer.provider }]);
      }
    } catch (err) {
      setMessages((previous) => previous.filter((m) => m.id !== optimisticId));
      setDraft(content);
      setError(err instanceof Error ? err.message : "Failed to send message.");
    } finally { setBusy(false); }
  }

  return <div className="flex h-full flex-col">
    <div className="flex gap-2 border-b border-zinc-200 bg-white px-4 py-3 sm:px-8">
      <Button variant={mode === "ask" ? "default" : "ghost"} onClick={() => setMode("ask")}>Ask</Button>
      <Button variant={mode === "capture" ? "default" : "ghost"} onClick={() => setMode("capture")}>Capture</Button>
    </div>
    <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8" aria-label="Conversation area">
      <div className="mx-auto flex max-w-2xl flex-col gap-4">
        {messages.map((m) => <div key={m.id} className={m.role === "user"
          ? "ml-auto max-w-[85%] rounded-lg border border-zinc-200 bg-white px-4 py-3 text-sm text-zinc-900 shadow-sm"
          : "mr-auto max-w-[90%] rounded-lg border border-zinc-200/80 bg-zinc-50 px-4 py-3 text-sm text-zinc-700"}>
          <div className="mb-1 flex items-center justify-between gap-4 text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            <span>{m.role === "user" ? "You" : "LIFE OS"}</span><div className="flex items-center gap-2">
              {m.captureStatus && <Badge variant={m.captureStatus === "processed" ? "success" : m.captureStatus === "failed" ? "error" : "neutral"}>{m.captureStatus}</Badge>}
              {m.provider === "mock" && <Badge variant="neutral">Mock AI</Badge>}<span>{m.timestamp}</span>
            </div>
          </div>
          <p className="whitespace-pre-wrap leading-relaxed">{m.content}</p>
          {!!m.citations?.length && <div className="mt-3 border-t border-zinc-200 pt-2 text-xs text-zinc-500"><strong>Sources</strong>
            {m.citations.map((citation, index) => <div key={`${citation.memory_id}-${index}`}>[{index + 1}] {citation.title} · {citation.excerpt}</div>)}
          </div>}
        </div>)}
        {busy && <div role="status" className="mr-auto flex items-center gap-2 rounded-lg border border-zinc-200/80 bg-zinc-50 px-4 py-3 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /><span>{mode === "capture" ? "Saving capture…" : "Searching memories…"}</span>
        </div>}
      </div>
    </div>
    <div className="border-t border-zinc-200 bg-white px-4 py-4 sm:px-8"><div className="mx-auto max-w-2xl">
      {error && <div role="alert" className="mb-3 flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"><AlertCircle className="h-4 w-4 shrink-0" /><span>{error}</span></div>}
      <form onSubmit={submit} className="flex items-center gap-2"><Input aria-label="Message input"
        placeholder={mode === "capture" ? "Capture a thought…" : "Ask about your saved memories…"}
        value={draft} onChange={(event) => setDraft(event.target.value)} disabled={busy} />
        <Button type="submit" size="icon" disabled={!draft.trim() || busy} aria-label="Send message">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
        </Button></form>
    </div></div>
  </div>;
}
