import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BrainView } from "@/components/brain-view";
import { ChatWorkspace } from "@/components/chat-workspace";
import { InboxView } from "@/components/inbox-view";
import type { CaptureItem, MemoryDetail, MemoryItem } from "@/lib/api-client";

const sampleCapture: CaptureItem = {
  id: "cap-1",
  user_id: "user-1",
  device_id: null,
  source_type: "text",
  raw_content: "Remember to review pgvector index tuning.",
  content_hash: "abc",
  idempotency_key: "key-1",
  status: "failed",
  processing_attempts: 1,
  error_message: "Simulated timeout",
  processed_at: null,
  metadata_json: {},
  created_at: "2026-12-21T12:00:00Z",
  updated_at: "2026-12-21T12:00:00Z",
};

const sampleMemory: MemoryItem = {
  id: "mem-1",
  user_id: "user-1",
  title: "pgvector index tuning",
  content: "Review pgvector index tuning for semantic search.",
  memory_type: "note",
  origin: "ai_extracted",
  status: "active",
  confidence: 0.85,
  is_user_edited: false,
  metadata_json: {},
  created_at: "2026-12-21T12:00:00Z",
  updated_at: "2026-12-21T12:00:00Z",
};

const sampleDetail: MemoryDetail = {
  ...sampleMemory,
  sources: [
    {
      id: "src-1",
      capture_id: "cap-1",
      excerpt: "review pgvector index tuning",
      capture_raw_content: "Remember to review pgvector index tuning.",
      capture_source_type: "text",
      created_at: "2026-12-21T12:00:00Z",
    },
  ],
  outgoing_relationships: [],
  incoming_relationships: [],
};

describe("Phase 2 Capture & Inbox & Brain", () => {
  it("creates a capture from ChatWorkspace and displays status badge", async () => {
    const onCreateCapture = vi.fn().mockResolvedValue({
      ...sampleCapture,
      status: "pending",
      error_message: null,
    });
    const onPollCapture = vi.fn().mockResolvedValue({
      ...sampleCapture,
      status: "processed",
      error_message: null,
    });

    render(
      <ChatWorkspace
        loadLatestSession={async () => null}
        onCreateCapture={onCreateCapture}
        onPollCapture={onPollCapture}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: "Capture" }));

    fireEvent.change(screen.getByLabelText("Message input"), {
      target: { value: "Review pgvector tuning" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));

    await waitFor(() => {
      expect(screen.getByText("pending")).toBeInTheDocument();
    });
    expect(onCreateCapture).toHaveBeenCalledTimes(1);
  });

  it("renders InboxView captures and retries failed capture", async () => {
    const loadCaptures = vi.fn().mockResolvedValue([sampleCapture]);
    const onRetryCapture = vi.fn().mockResolvedValue({
      ...sampleCapture,
      status: "pending",
      error_message: null,
    });

    render(
      <InboxView loadCaptures={loadCaptures} onRetryCapture={onRetryCapture} />
    );

    await waitFor(() => {
      expect(
        screen.getByText("Remember to review pgvector index tuning.")
      ).toBeInTheDocument();
    });
    expect(screen.getByText("failed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(onRetryCapture).toHaveBeenCalledWith("cap-1");
    });
    expect(screen.getByText("pending")).toBeInTheDocument();
  });

  it("renders BrainView memories, search, and source provenance detail", async () => {
    const loadMemories = vi.fn().mockResolvedValue([sampleMemory]);
    const searchMemories = vi.fn().mockResolvedValue([
      { memory: sampleMemory, score: 0.92, match_type: "hybrid" },
    ]);
    const loadMemoryDetail = vi.fn().mockResolvedValue(sampleDetail);

    render(
      <BrainView
        loadMemories={loadMemories}
        searchMemories={searchMemories}
        loadMemoryDetail={loadMemoryDetail}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("pgvector index tuning")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("pgvector index tuning"));
    await waitFor(() => {
      expect(screen.getByText("Original Sources (1)")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Remember to review pgvector index tuning.")
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Search memories"), {
      target: { value: "pgvector" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run search" }));
    await waitFor(() => {
      expect(searchMemories).toHaveBeenCalledWith("pgvector", "hybrid");
    });
  });
});
