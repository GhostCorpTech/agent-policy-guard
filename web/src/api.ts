import type { Call, Lang, Letter, LiveEvent, PlayResult, Scenario } from "./types";

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as T;
}

export const getScenario = () => fetch("/api/scenario").then((r) => json<Scenario>(r));

export const play = (requestId: string, lang: Lang, calls: Call[]) =>
  fetch("/api/play", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ request_id: requestId, lang, calls }),
  }).then((r) => json<PlayResult>(r));

/** Error codes of the live mode come as `{"detail": "<code>"}`. */
export class LiveError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

async function live(path: string, key: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(`/api/live/${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
  });
  if (response.ok) return response;
  const body: unknown = await response.json().catch(() => null);
  const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
  throw new LiveError(typeof detail === "string" ? detail : `http_${response.status}`);
}

export const getKey = (key: string) =>
  live("key", key).then((r) => json<{ expires_at: string; remaining: number }>(r));

export const sendReport = (key: string, letter: Letter, steps: unknown) =>
  live("reports", key, {
    method: "POST",
    body: JSON.stringify({ ...letter, consent: true, steps: JSON.stringify(steps).slice(0, 20000) }),
  });

/** Reads the event stream by hand: EventSource can send neither a body nor a header. */
export async function runLetter(
  key: string,
  letter: Letter,
  onEvent: (event: LiveEvent) => void,
  signal: AbortSignal,
) {
  const response = await live("runs", key, { method: "POST", body: JSON.stringify(letter), signal });
  if (!response.body) throw new LiveError("no_stream");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const match = /^event: (.+)\ndata: (.+)$/s.exec(block);
      if (match?.[1] && match[2]) {
        onEvent({ event: match[1], ...JSON.parse(match[2]) } as LiveEvent);
      }
    }
  }
}
