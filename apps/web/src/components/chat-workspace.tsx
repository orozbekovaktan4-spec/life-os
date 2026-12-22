"use client";

import * as React from "react";
import { AlertCircle, ArrowUp, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient, type CaptureItem } from "@/lib/api-client";

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  captureId?: string;
  captureStatus?: string;
}

export interface ChatWorkspaceProps {
  initialMessages?: ChatMessageItem[];
  onSendMessage?: (content: string) => Promise<string | void>;
  onCreateCapture?: (content: string, idempotencyKey: string) => Promise<CaptureItem>;
  onPollCapture?: (captureId: string) => Promise<CaptureItem>;
}

const DEFAULT_MESSAGES: ChatMessageItem[] = [
  {
    id: "welcome",
    role: "assistant",
    content:
      "LIFE OS is ready. Capture any thought below to save it to your Inbox and extract structured memories.",
    timestamp: "System",
  },
];

export function ChatWorkspace({
  initialMessages = DEFAULT_MESSAGES,
  onSendMessage,
  onCreateCapture = (raw_content, idempotency_key) =>
    apiClient.createCapture({ source_type: "text", raw_content, idempotency_key }),
  onPollCapture = (captureId) => apiClient.getCapture(captureId),
}: ChatWorkspaceProps) {
  const [messages, setMessages] =
    React.useState<ChatMessageItem[]>(initialMessages);
  const [draft, setDraft] = React.useState("");
  const [isSending, setIsSending] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    const pendingMessages = messages.filter(
      (m) =>
        m.captureId &&
        (m.captureStatus === "pending" || m.captureStatus === "processing")
    );
    if (pendingMessages.length === 0) return;

    const timer = setInterval(() => {
      pendingMessages.forEach((msg) => {
        if (!msg.captureId) return;
        onPollCapture(msg.captureId)
          .then((updated) => {
            setMessages((prev) =>
              prev.map((item) =>
                item.id === msg.id
                  ? {
                      ...item,
                      captureStatus: updated.status,
                      content:
                        updated.status === "processed"
                          ? "Saved and processed into structured memory."
                          : updated.status === "failed"
                            ? `Saved to Inbox, but processing failed: ${updated.error_message ?? "Unknown error"}`
                            : item.content,
                    }
                  : item
              )
            );
          })
          .catch(() => {
            // Keep existing status if transient poll fails
          });
      });
    }, 1500);

    return () => clearInterval(timer);
  }, [messages, onPollCapture]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = draft.trim();
    if (!trimmed || isSending) return;

    setError(null);
    const userMessage: ChatMessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: "Just now",
    };

    setMessages((prev) => [...prev, userMessage]);
    setDraft("");
    setIsSending(true);

    try {
      if (onSendMessage) {
        const reply = await onSendMessage(trimmed);
        setMessages((prev) => [
          ...prev,
          {
            id: `assistant-${Date.now()}`,
            role: "assistant",
            content: reply ?? "Captured.",
            timestamp: "Just now",
          },
        ]);
      } else {
        const idempotencyKey = `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        const capture = await onCreateCapture(trimmed, idempotencyKey);
        setMessages((prev) => [
          ...prev,
          {
            id: `assistant-${Date.now()}`,
            role: "assistant",
            content:
              capture.status === "processed"
                ? "Saved and processed into structured memory."
                : "Saved to Inbox. Queued for memory extraction…",
            timestamp: "Just now",
            captureId: capture.id,
            captureStatus: capture.status,
          },
        ]);
      }
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to send message.";
      setError(message);
    } finally {
      setIsSending(false);
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div
        className="flex-1 overflow-y-auto px-4 py-6 sm:px-8"
        aria-label="Conversation area"
      >
        <div className="mx-auto flex max-w-2xl flex-col gap-4">
          {messages.map((message) => (
            <div
              key={message.id}
              className={
                message.role === "user"
                  ? "ml-auto max-w-[85%] rounded-lg border border-zinc-200 bg-white px-4 py-3 text-sm text-zinc-900 shadow-sm"
                  : "mr-auto max-w-[90%] rounded-lg border border-zinc-200/80 bg-zinc-50 px-4 py-3 text-sm text-zinc-700"
              }
            >
              <div className="mb-1 flex items-center justify-between gap-4 text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                <span>{message.role === "user" ? "You" : "LIFE OS"}</span>
                <div className="flex items-center gap-2">
                  {message.captureStatus && (
                    <Badge
                      variant={
                        message.captureStatus === "processed"
                          ? "success"
                          : message.captureStatus === "failed"
                            ? "error"
                            : "neutral"
                      }
                    >
                      {message.captureStatus}
                    </Badge>
                  )}
                  <span>{message.timestamp}</span>
                </div>
              </div>
              <p className="whitespace-pre-wrap leading-relaxed">
                {message.content}
              </p>
            </div>
          ))}

          {isSending && (
            <div
              role="status"
              className="mr-auto flex items-center gap-2 rounded-lg border border-zinc-200/80 bg-zinc-50 px-4 py-3 text-sm text-zinc-500"
            >
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Saving capture…</span>
            </div>
          )}
        </div>
      </div>

      <div className="border-t border-zinc-200 bg-white px-4 py-4 sm:px-8">
        <div className="mx-auto max-w-2xl">
          {error && (
            <div
              role="alert"
              className="mb-3 flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex items-center gap-2">
            <Input
              aria-label="Message input"
              placeholder="Capture a thought, note, link, or reminder…"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={isSending}
            />
            <Button
              type="submit"
              size="icon"
              disabled={!draft.trim() || isSending}
              aria-label="Send message"
            >
              {isSending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <ArrowUp className="h-4 w-4" />
              )}
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
