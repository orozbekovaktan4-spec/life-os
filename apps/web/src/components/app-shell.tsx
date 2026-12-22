"use client";

import * as React from "react";
import {
  Brain,
  CheckSquare,
  Inbox,
  Menu,
  MessageSquare,
  Settings,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { BrainView } from "@/components/brain-view";
import { ChatWorkspace } from "@/components/chat-workspace";
import { InboxView } from "@/components/inbox-view";
import { PlaceholderView } from "@/components/placeholder-view";
import { apiClient, type HealthResponse } from "@/lib/api-client";
import { cn } from "@/lib/utils";

export type NavSection = "chat" | "brain" | "inbox" | "tasks" | "settings";

const NAV_ITEMS: {
  id: NavSection;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  description: string;
}[] = [
  {
    id: "chat",
    label: "Chat",
    icon: MessageSquare,
    description: "Conversational interface to your personal context.",
  },
  {
    id: "brain",
    label: "Brain",
    icon: Brain,
    description:
      "Structured, editable memories and relationships will appear here.",
  },
  {
    id: "inbox",
    label: "Inbox",
    icon: Inbox,
    description:
      "Unprocessed captures from iPhone, Mac, Web, and Telegram will appear here.",
  },
  {
    id: "tasks",
    label: "Tasks",
    icon: CheckSquare,
    description:
      "Personal tasks and AI-suggested next actions awaiting your approval will appear here.",
  },
  {
    id: "settings",
    label: "Settings",
    icon: Settings,
    description:
      "Connected devices, sync status, and privacy controls will appear here.",
  },
];

export interface AppShellProps {
  initialSection?: NavSection;
  healthCheck?: () => Promise<HealthResponse>;
}

export function AppShell({
  initialSection = "chat",
  healthCheck = () => apiClient.getHealth(),
}: AppShellProps) {
  const [activeSection, setActiveSection] =
    React.useState<NavSection>(initialSection);
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const [healthStatus, setHealthStatus] = React.useState<
    "checking" | "ok" | "degraded" | "offline"
  >("checking");

  React.useEffect(() => {
    let active = true;
    healthCheck()
      .then((res) => {
        if (!active) return;
        setHealthStatus(res.status === "ok" ? "ok" : "degraded");
      })
      .catch(() => {
        if (!active) return;
        setHealthStatus("offline");
      });
    return () => {
      active = false;
    };
  }, [healthCheck]);

  const currentNav =
    NAV_ITEMS.find((item) => item.id === activeSection) ?? NAV_ITEMS[0];

  return (
    <div className="flex h-screen w-full overflow-hidden bg-zinc-50 text-zinc-900">
      {/* Desktop sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-zinc-200 bg-white md:flex">
        <div className="flex h-14 items-center justify-between border-b border-zinc-200 px-4">
          <span className="text-sm font-semibold tracking-tight text-zinc-900">
            LIFE OS
          </span>
          <Badge
            variant={
              healthStatus === "ok"
                ? "success"
                : healthStatus === "checking"
                  ? "neutral"
                  : "error"
            }
          >
            {healthStatus === "ok"
              ? "Connected"
              : healthStatus === "checking"
                ? "Checking"
                : healthStatus === "degraded"
                  ? "Degraded"
                  : "Offline"}
          </Badge>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = item.id === activeSection;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveSection(item.id)}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-zinc-100 text-zinc-900"
                    : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-zinc-200 px-4 py-3 text-xs text-zinc-400">
          Personal AI Operating System
        </div>
      </aside>

      {/* Mobile drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-zinc-900/20"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col border-r border-zinc-200 bg-white">
            <div className="flex h-14 items-center justify-between border-b border-zinc-200 px-4">
              <span className="text-sm font-semibold tracking-tight">
                LIFE OS
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close navigation"
                onClick={() => setMobileMenuOpen(false)}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            <nav className="flex-1 space-y-1 p-3" aria-label="Mobile navigation">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const isActive = item.id === activeSection;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setActiveSection(item.id);
                      setMobileMenuOpen(false);
                    }}
                    className={cn(
                      "flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium",
                      isActive
                        ? "bg-zinc-100 text-zinc-900"
                        : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-zinc-200 bg-white px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden"
              aria-label="Open navigation"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="h-4 w-4" />
            </Button>
            <h1 className="text-sm font-semibold text-zinc-900">
              {currentNav.label}
            </h1>
          </div>
          <span className="text-xs text-zinc-400">Suggestions only</span>
        </header>

        <main className="min-h-0 flex-1">
          {activeSection === "chat" ? (
            <ChatWorkspace />
          ) : activeSection === "inbox" ? (
            <InboxView />
          ) : activeSection === "brain" ? (
            <BrainView />
          ) : (
            <PlaceholderView
              title={currentNav.label}
              description={currentNav.description}
            />
          )}
        </main>
      </div>
    </div>
  );
}
