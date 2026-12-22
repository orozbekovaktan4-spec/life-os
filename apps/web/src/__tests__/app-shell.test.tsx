import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/app-shell";
import { ChatWorkspace } from "@/components/chat-workspace";

describe("AppShell", () => {
  it("renders navigation items and displays connected health badge", async () => {
    const mockHealth = vi.fn().mockResolvedValue({
      status: "ok",
      app_name: "LIFE OS",
      version: "0.1.0",
      environment: "test",
      dependencies: {
        database: { status: "ok" },
        redis: { status: "ok" },
      },
    });

    render(<AppShell healthCheck={mockHealth} />);

    expect(screen.getAllByText("LIFE OS").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("button", { name: "Chat" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Brain" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Inbox" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tasks" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Settings" })
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Connected")).toBeInTheDocument();
    });
  });

  it("switches views when selecting navigation items", async () => {
    const mockHealth = vi.fn().mockResolvedValue({
      status: "ok",
      app_name: "LIFE OS",
      version: "0.1.0",
      environment: "test",
      dependencies: {},
    });

    render(<AppShell healthCheck={mockHealth} />);

    fireEvent.click(screen.getByRole("button", { name: "Brain" }));
    expect(screen.getByLabelText("Search memories")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Tasks" }));
    expect(
      screen.getByText(
        "Personal tasks and AI-suggested next actions awaiting your approval will appear here."
      )
    ).toBeInTheDocument();
  });

  it("displays offline status when health check fails", async () => {
    const mockHealth = vi.fn().mockRejectedValue(new Error("Network error"));

    render(<AppShell healthCheck={mockHealth} />);

    await waitFor(() => {
      expect(screen.getByText("Offline")).toBeInTheDocument();
    });
  });
});

describe("ChatWorkspace", () => {
  it("submits a question and renders a sourced answer", async () => {
    const onAskQuestion = vi.fn().mockResolvedValue({
      user_message: { id: "u1", content: "Plan my week" },
      assistant_message: { id: "a1", content: "Review the roadmap [1]." },
      citations: [{ memory_id: "m1", capture_id: "c1", title: "Roadmap", excerpt: "Review roadmap" }],
      provider: "mock",
    });
    render(<ChatWorkspace loadLatestSession={async () => null}
      onCreateSession={async () => ({ id: "s1", title: null, status: "active", created_at: "", updated_at: "" })}
      onAskQuestion={onAskQuestion} />);

    const input = screen.getByLabelText("Message input");
    fireEvent.change(input, { target: { value: "Plan my week" } });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));

    expect(screen.getByText("Plan my week")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("Review the roadmap [1].")).toBeInTheDocument();
    });
    expect(onAskQuestion).toHaveBeenCalledWith("s1", "Plan my week");
    expect(screen.getByText(/Roadmap · Review roadmap/)).toBeInTheDocument();
  });

  it("shows error banner when sending fails", async () => {
    const onAskQuestion = vi
      .fn()
      .mockRejectedValue(new Error("Backend unavailable"));
    render(<ChatWorkspace loadLatestSession={async () => null}
      onCreateSession={async () => ({ id: "s1", title: null, status: "active", created_at: "", updated_at: "" })}
      onAskQuestion={onAskQuestion} />);

    const input = screen.getByLabelText("Message input");
    fireEvent.change(input, { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Backend unavailable"
      );
    });
  });
});
