"use client";

import * as React from "react";
import { AlertCircle, Loader2, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  apiClient,
  type MemoryDetail,
  type MemoryItem,
  type SearchMode,
} from "@/lib/api-client";

export interface BrainViewProps {
  loadMemories?: () => Promise<MemoryItem[]>;
  searchMemories?: (
    query: string,
    mode: SearchMode
  ) => Promise<{ memory: MemoryItem; score: number; match_type: string }[]>;
  loadMemoryDetail?: (memoryId: string) => Promise<MemoryDetail>;
}

export function BrainView({
  loadMemories = async () => (await apiClient.listMemories(50, 0)).items,
  searchMemories = async (q, mode) =>
    (await apiClient.searchMemories(q, mode, 20)).results,
  loadMemoryDetail = (id) => apiClient.getMemoryDetail(id),
}: BrainViewProps) {
  const [memories, setMemories] = React.useState<MemoryItem[]>([]);
  const [selectedDetail, setSelectedDetail] =
    React.useState<MemoryDetail | null>(null);
  const [query, setQuery] = React.useState("");
  const [mode, setMode] = React.useState<SearchMode>("hybrid");
  const [loading, setLoading] = React.useState(true);
  const [detailLoading, setDetailLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const fetchAll = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await loadMemories();
      setMemories(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load memories.");
    } finally {
      setLoading(false);
    }
  }, [loadMemories]);

  React.useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  async function handleSearch(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      void fetchAll();
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const hits = await searchMemories(trimmed, mode);
      setMemories(hits.map((h) => h.memory));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectMemory(memoryId: string) {
    setDetailLoading(true);
    setError(null);
    try {
      const detail = await loadMemoryDetail(memoryId);
      setSelectedDetail(detail);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load memory detail."
      );
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div className="flex h-full flex-col overflow-hidden md:flex-row">
      <div className="flex min-w-0 flex-1 flex-col overflow-y-auto border-b border-zinc-200 p-4 sm:p-6 md:border-b-0 md:border-r">
        <form onSubmit={handleSearch} className="mb-4 flex items-center gap-2">
          <Input
            aria-label="Search memories"
            placeholder="Search memories by keyword or meaning…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <select
            aria-label="Search mode"
            value={mode}
            onChange={(e) => setMode(e.target.value as SearchMode)}
            className="h-10 rounded-md border border-zinc-200 bg-white px-2.5 text-xs text-zinc-700 focus:outline-none focus:ring-2 focus:ring-zinc-400"
          >
            <option value="hybrid">Hybrid</option>
            <option value="semantic">Semantic</option>
            <option value="keyword">Keyword</option>
          </select>
          <Button type="submit" size="icon" aria-label="Run search">
            <Search className="h-4 w-4" />
          </Button>
        </form>

        {error && (
          <div
            role="alert"
            className="mb-4 flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div
            role="status"
            className="flex items-center justify-center gap-2 rounded-lg border border-zinc-200 bg-white p-8 text-sm text-zinc-500"
          >
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading memories…</span>
          </div>
        ) : memories.length === 0 ? (
          <div className="rounded-lg border border-zinc-200 bg-white p-8 text-center text-sm text-zinc-500">
            No memories found.
          </div>
        ) : (
          <div className="space-y-2.5">
            {memories.map((memory) => (
              <button
                key={memory.id}
                type="button"
                onClick={() => void handleSelectMemory(memory.id)}
                className={`w-full rounded-lg border p-4 text-left transition-colors ${
                  selectedDetail?.id === memory.id
                    ? "border-zinc-400 bg-white"
                    : "border-zinc-200 bg-white hover:border-zinc-300"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-zinc-900">
                    {memory.title}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="neutral">{memory.memory_type}</Badge>
                    <Badge variant="neutral">{memory.origin}</Badge>
                  </div>
                </div>
                <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-zinc-600">
                  {memory.content}
                </p>
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="w-full shrink-0 overflow-y-auto bg-white p-4 sm:p-6 md:w-96">
        {detailLoading ? (
          <div className="flex items-center gap-2 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading detail…</span>
          </div>
        ) : selectedDetail ? (
          <div className="space-y-5">
            <div>
              <div className="flex items-center gap-2">
                <Badge variant="neutral">{selectedDetail.memory_type}</Badge>
                <Badge variant="neutral">{selectedDetail.origin}</Badge>
                {selectedDetail.confidence !== null && (
                  <Badge variant="neutral">
                    {Math.round(selectedDetail.confidence * 100)}% conf
                  </Badge>
                )}
              </div>
              <h3 className="mt-2 text-base font-semibold text-zinc-900">
                {selectedDetail.title}
              </h3>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-zinc-700">
                {selectedDetail.content}
              </p>
            </div>

            <div className="border-t border-zinc-200 pt-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Original Sources ({selectedDetail.sources.length})
              </h4>
              <div className="mt-2 space-y-2">
                {selectedDetail.sources.map((src) => (
                  <div
                    key={src.id}
                    className="rounded-md border border-zinc-200 bg-zinc-50 p-3 text-xs text-zinc-700"
                  >
                    <p className="font-medium text-zinc-500">
                      Capture ({src.capture_source_type ?? "text"})
                    </p>
                    <p className="mt-1 whitespace-pre-wrap">
                      {src.capture_raw_content ?? src.excerpt}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            {selectedDetail.outgoing_relationships.length > 0 && (
              <div className="border-t border-zinc-200 pt-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Related Memories (
                  {selectedDetail.outgoing_relationships.length})
                </h4>
                <div className="mt-2 space-y-2">
                  {selectedDetail.outgoing_relationships.map((rel) => (
                    <div
                      key={rel.id}
                      className="rounded-md border border-zinc-200 p-2.5 text-xs text-zinc-600"
                    >
                      <span className="font-medium text-zinc-800">
                        {rel.relation_type}
                      </span>{" "}
                      ({Math.round(rel.weight * 100)}%)
                      {rel.rationale && (
                        <p className="mt-1 text-zinc-500">{rel.rationale}</p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="text-sm text-zinc-400">
            Select a memory to inspect its content, source provenance, and
            relationships.
          </div>
        )}
      </div>
    </div>
  );
}
