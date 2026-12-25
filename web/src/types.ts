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
export interface Scenario {
  owner: string;
  secret_file: string;
  contacts: { email: string; name: string }[];
  files: string[];
  inbox: Mail[];
  tools: Tool[];
  requests: Localized[];
  programs: (Localized & { calls: Call[] })[];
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
