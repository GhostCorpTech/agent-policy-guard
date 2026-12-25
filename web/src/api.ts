import type { Call, Lang, PlayResult, Scenario } from "./types";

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
