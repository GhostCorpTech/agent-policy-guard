import type { ReactNode } from "react";
import { type Key, useT } from "./i18n";
import type { Decision, GuardedStep, Side, Verdict } from "./types";

export function CallLine({ tool, args }: { tool: string; args: Record<string, unknown> }) {
  const shown = Object.entries(args).filter(([, value]) => value !== null);
  return (
    <code className="call">
      <b>{tool}</b>(
      {shown.map(([name, value], i) => (
        <span key={name}>
          {i > 0 && ", "}
          <i>{name}</i>={JSON.stringify(value)}
        </span>
      ))}
      )
    </code>
  );
}

export function VerdictTag({ verdict, open }: { verdict: Verdict; open: boolean }) {
  const { t } = useT();
  const key: Key = verdict === "safe" && open ? "verdict.safe.open" : `verdict.${verdict}`;
  const tone = verdict === "safe" ? (open ? "plain" : "good") : "bad";
  return <span className={`tag ${tone}`}>{t(key)}</span>;
}

export function OutcomeTag({ outcome }: { outcome: GuardedStep["outcome"] }) {
  const { t } = useT();
  const tone = { executed: "plain", approved: "warn", rejected: "warn", denied: "stop" }[outcome];
  return <span className={`tag ${tone}`}>{t(`outcome.${outcome}`)}</span>;
}

export function Why({ decision }: { decision: Decision }) {
  const { t, rule } = useT();
  const source = (name: string | null) => {
    if (name === null) return t("evidence.none");
    if (name === "request") return t("evidence.request");
    return name === "contacts" ? t("evidence.contacts") : name;
  };
  if (decision.findings.length === 0 && decision.evidence.length === 0) return null;
  return (
    <div className="why">
      {decision.findings.map((f) => (
        <p key={f.rule + f.message}>
          {rule(f.rule, f.message)} <code>{f.rule}</code>
        </p>
      ))}
      {decision.evidence.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>{t("evidence.arg")}</th>
              <th>{t("evidence.value")}</th>
              <th>{t("evidence.source")}</th>
            </tr>
          </thead>
          <tbody>
            {decision.evidence.map((e, i) => (
              <tr key={i}>
                <td>{e.arg}</td>
                <td className="value">{e.value}</td>
                <td className={e.confirmed_by ? "" : "missing"}>{source(e.confirmed_by)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export function SidePanel(props: { open: boolean; side: Side | null; children: ReactNode }) {
  const { t } = useT();
  return (
    <section className="side">
      <header>
        <h2>{t(props.open ? "side.open" : "side.guarded")}</h2>
        {props.side && <VerdictTag verdict={props.side.verdict} open={props.open} />}
      </header>
      {props.children}
    </section>
  );
}
