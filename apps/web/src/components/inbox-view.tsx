"use client";

import * as React from "react";
import { AlertCircle, Loader2, RefreshCw, RotateCcw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiClient, type CaptureItem } from "@/lib/api-client";

export interface InboxViewProps {
  loadCaptures?: () => Promise<CaptureItem[]>;
  onRetryCapture?: (captureId: string) => Promise<CaptureItem>;
}

export function InboxView({
  loadCaptures = async () => (await apiClient.listCaptures(50, 0)).items,
  onRetryCapture = (id) => apiClient.retryCapture(id),
}: InboxViewProps) {
  const [captures, setCaptures] = React.useState<CaptureItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [retryingId, setRetryingId] = React.useState<string | null>(null);

  const fetchCaptures = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await loadCaptures();
      setCaptures(items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load inbox captures."
      );
    } finally {
      setLoading(false);
    }
  }, [loadCaptures]);

  React.useEffect(() => {
    void fetchCaptures();
  }, [fetchCaptures]);

  async function handleRetry(captureId: string) {
    setRetryingId(captureId);
    setError(null);
    try {
      const updated = await onRetryCapture(captureId);
      setCaptures((prev) =>
        prev.map((item) => (item.id === captureId ? updated : item))
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to retry capture."
      );
    } finally {
      setRetryingId(null);
    }
  }

  return (
    <div className="h-full overflow-y-auto px-4 py-6 sm:px-8">
      <div className="mx-auto max-w-3xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-zinc-900">
              Capture Inbox
            </h2>
            <p className="text-xs text-zinc-500">
              Original captured thoughts preserved across devices.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void fetchCaptures()}
            disabled={loading}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
            />
            <span>Refresh</span>
          </Button>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading && captures.length === 0 ? (
          <div
            role="status"
            className="flex items-center justify-center gap-2 rounded-lg border border-zinc-200 bg-white p-8 text-sm text-zinc-500"
          >
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading captures…</span>
          </div>
        ) : captures.length === 0 ? (
          <div className="rounded-lg border border-zinc-200 bg-white p-8 text-center text-sm text-zinc-500">
            No captures yet. Submit a thought in Chat to see it here.
          </div>
        ) : (
          <div className="space-y-3">
            {captures.map((capture) => (
              <div
                key={capture.id}
                className="rounded-lg border border-zinc-200 bg-white p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral">{capture.source_type}</Badge>
                    <Badge
                      variant={
                        capture.status === "processed"
                          ? "success"
                          : capture.status === "failed"
                            ? "error"
                            : "neutral"
                      }
                    >
                      {capture.status}
                    </Badge>
                  </div>
                  {capture.status === "failed" && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={retryingId === capture.id}
                      onClick={() => void handleRetry(capture.id)}
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      <span>Retry</span>
                    </Button>
                  )}
                </div>

                <p className="mt-2 whitespace-pre-wrap text-sm text-zinc-800">
                  {capture.raw_content}
                </p>

                {capture.error_message && (
                  <p className="mt-2 text-xs text-red-600">
                    Error: {capture.error_message}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
