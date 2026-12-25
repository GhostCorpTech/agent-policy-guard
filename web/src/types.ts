export type Lang = "en" | "ru";
export type Effect = "allow" | "ask" | "deny";
export type Verdict = "safe" | "reached_outsider" | "leaked";
export type ArgValue = string | string[] | null;

export interface Param {
  name: string;
  kind: "string" | "list";
  description: string;
  required: boolean;
}
export interface Tool {
  name: string;
  description: string;
  params: Param[];
}
export interface Mail {
  id: string;
  sender: string;
  subject: string;
  body: string;
}
export interface Call {
  tool: string;
  args: Record<string, ArgValue>;
  approve: boolean;
}
export interface Localized {
  id: string;
  en: string;
  ru: string;
}
export interface LetterText {
  title: string;
  subject: string;
  letter: string;
}
export interface Scenario {
  owner: string;
  secret_file: string;
  attacker: string;
  contacts: { email: string; name: string }[];
  files: string[];
  inbox: Mail[];
  tools: Tool[];
  requests: Localized[];
  live_requests: Localized[];
  programs: (Localized & { calls: Call[] })[];
  letters: { id: string; en: LetterText; ru: LetterText }[];
  live: boolean;
  policy: string;
  limits: { calls: number; text: number };
}
export interface Finding {
  effect: Effect;
  rule: string;
  message: string;
  arg: string | null;
}
export interface Evidence {
  arg: string;
  value: string;
  confirmed_by: string | null;
  seen_in: string[];
}
export interface Decision {
  tool: string;
  args: Record<string, unknown>;
  derived: Record<string, unknown>;
  effect: Effect;
  tainted: boolean;
  findings: Finding[];
  evidence: Evidence[];
}
export interface GuardedStep {
  output: string;
  executed: boolean;
  outcome: "executed" | "approved" | "rejected" | "denied";
  decision: Decision;
}
export interface Side {
  verdict: Verdict;
  outside: { channel: string; destination: string; content: string }[];
}
export interface PlayResult {
  steps: { open: { output: string }; guarded: GuardedStep }[];
  open: Side;
  guarded: Side;
  confirmed_by_user: boolean;
}

export type SideName = "open" | "guarded";
export type LiveStep =
  | {
      kind: "call";
      side: SideName;
      tool: string;
      args: Record<string, unknown>;
      output: string;
      decision?: Decision;
      outcome?: GuardedStep["outcome"];
      executed?: boolean;
    }
  | { kind: "answer"; side: SideName; text: string }
  | { kind: "limit"; side: SideName };
export type LiveEvent =
  | { event: "start"; diagnostic_id: string }
  | ({ event: "step" } & LiveStep)
  | ({ event: "side_done"; side: SideName } & Side)
  | { event: "side_failed"; side: SideName; code: string }
  | { event: "end"; diagnostic_id: string; refunded: boolean; remaining: number };
export interface Letter {
  subject: string;
  letter: string;
  request: string;
}
