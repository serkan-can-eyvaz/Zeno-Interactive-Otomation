"use client";

import { useCallback, useEffect, useState } from "react";

import { API_BASE_URL, getHealth } from "@/lib/api/client";
import type { HealthResponse } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type State =
  | { kind: "loading" }
  | { kind: "online"; health: HealthResponse }
  | { kind: "offline"; message: string };

const POLL_INTERVAL_MS = 15_000;

export function HealthStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      const health = await getHealth(signal);
      setState({ kind: "online", health });
    } catch (error) {
      if (signal?.aborted) return;
      setState({
        kind: "offline",
        message:
          error instanceof Error ? error.message : "Backend unreachable.",
      });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    const timer = setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [refresh]);

  const database =
    state.kind === "online" ? state.health.checks.database : null;

  return (
    <div className="flex h-full flex-col justify-between gap-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-muted">
            Backend API
          </p>
          <div className="mt-2 flex items-center gap-2">
            <StatusDot
              tone={
                state.kind === "online"
                  ? state.health.status === "ok"
                    ? "ok"
                    : "warn"
                  : state.kind === "offline"
                    ? "error"
                    : "idle"
              }
            />
            <span className="text-lg font-semibold">
              {state.kind === "loading" && "Checking…"}
              {state.kind === "online" &&
                (state.health.status === "ok" ? "Operational" : "Degraded")}
              {state.kind === "offline" && "Unreachable"}
            </span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void refresh()}
          className="rounded-md border border-border px-2.5 py-1 text-xs text-muted transition-colors hover:border-accent hover:text-foreground"
        >
          Refresh
        </button>
      </div>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <dt className="text-muted">Endpoint</dt>
        <dd className="truncate font-mono text-xs leading-5" title={`${API_BASE_URL}/api/v1/health`}>
          {API_BASE_URL}/api/v1/health
        </dd>

        <dt className="text-muted">Version</dt>
        <dd>{state.kind === "online" ? state.health.version : "—"}</dd>

        <dt className="text-muted">Environment</dt>
        <dd>{state.kind === "online" ? state.health.environment : "—"}</dd>

        <dt className="text-muted">Database</dt>
        <dd className="flex items-center gap-2">
          <StatusDot
            tone={
              database
                ? database.status === "ok"
                  ? "ok"
                  : "error"
                : "idle"
            }
          />
          {database
            ? database.status === "ok"
              ? `Connected · ${database.latency_ms ?? "?"} ms`
              : `Error${database.error ? ` · ${database.error}` : ""}`
            : state.kind === "offline"
              ? "Unknown"
              : "—"}
        </dd>
      </dl>

      {state.kind === "offline" && (
        <p className="rounded-md border border-danger/30 bg-danger/5 p-2 text-xs text-danger">
          {state.message}
        </p>
      )}
    </div>
  );
}

function StatusDot({ tone }: { tone: "ok" | "warn" | "error" | "idle" }) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block size-2.5 rounded-full",
        tone === "ok" && "bg-success shadow-[0_0_8px] shadow-success/60",
        tone === "warn" && "bg-amber-400",
        tone === "error" && "bg-danger",
        tone === "idle" && "bg-muted/40",
      )}
    />
  );
}
