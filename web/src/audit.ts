import { useEffect, useReducer, useRef } from "react";
import { query } from "./route";
import type { AuditEvent, Lang, Ref, Report, WindowRead } from "./types";

export interface Step { name: string; state: string; ms: number; bytes: number }

export interface Progress {
  id: string | null;
  rows: number | null;
  windows: WindowRead[];
  statsRows: number | null;
  steps: Step[];
  bytes: number;
}

export type AuditState =
  | { phase: "idle" }
  | { phase: "running"; progress: Progress }
  | { phase: "done"; report: Report }
  | { phase: "failed"; error: string };

const START: Progress = { id: null, rows: null, windows: [], statsRows: null, steps: [], bytes: 0 };
type Action = { do: "start" } | { do: "reset" } | { do: "event"; event: AuditEvent };

function advance(p: Progress, e: AuditEvent): Progress {
  switch (e.type) {
    case "step": return { ...p, steps: [...p.steps, e], bytes: Math.max(p.bytes, e.total_bytes) };
    case "dataset": return { ...p, id: e.id };
    case "size": return { ...p, rows: e.rows };
    case "window": return { ...p, windows: [...p.windows.filter((w) => w.start !== e.start), e] };
    case "stats": return { ...p, statsRows: e.rows };
    default: return p;
  }
}

function reduce(state: AuditState, action: Action): AuditState {
  if (action.do === "reset") return { phase: "idle" };
  if (action.do === "start") return { phase: "running", progress: START };
  const { event } = action;
  if (event.type === "report") return { phase: "done", report: event.report };
  if (event.type === "error") return { phase: "failed", error: event.error };
  return state.phase === "running" ? { ...state, progress: advance(state.progress, event) } : state;
}

/** EventSource reconnects by itself, which would silently rerun an audit. fetch does not. */
async function* readEvents(url: string, signal: AbortSignal): AsyncGenerator<AuditEvent> {
  const response = await fetch(url, { signal });
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => ({ error: "internal" }));
    yield { type: "error", error: typeof body.error === "string" ? body.error : "internal" };
    return;
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const parts = buffer.split("\n\n");
    buffer = parts.pop()!;
    for (const part of parts) if (part.startsWith("data: ")) yield JSON.parse(part.slice(6));
  }
}

export function useAudit(ref: Ref | null, lang: Lang, run: number): AuditState {
  const [state, dispatch] = useReducer(reduce, { phase: "idle" });
  const last = useRef({ target: "", run: 0 });
  const target = ref ? query(ref, "en") : "";

  useEffect(() => {
    if (!ref) { last.current = { target: "", run }; dispatch({ do: "reset" }); return; }
    const abort = new AbortController();
    const languageOnly = last.current.target === target && last.current.run === run;
    const refresh = last.current.target === target && last.current.run !== run;
    last.current = { target, run };
    if (!languageOnly) dispatch({ do: "start" });
    (async () => {
      let finished = false;
      try {
        for await (const event of readEvents(`/api/audit/stream?${query(ref, lang)}${refresh ? "&refresh=true" : ""}`, abort.signal)) {
          finished ||= event.type === "report" || event.type === "error";
          dispatch({ do: "event", event });
        }
        if (!finished) dispatch({ do: "event", event: { type: "error", error: "offline" } });
      } catch {
        if (!abort.signal.aborted) dispatch({ do: "event", event: { type: "error", error: "offline" } });
      }
    })();
    return () => abort.abort();
    // `target` stands for `ref`, whose identity changes on every navigation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, lang, run]);

  return state;
}
