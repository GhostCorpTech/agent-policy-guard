import { useEffect, useRef, useState } from "react";
import { play } from "./api";
import { useT } from "./i18n";
import { CallLine, OutcomeTag, SidePanel, Why } from "./Steps";
import type { ArgValue, Call, PlayResult, Scenario, Tool } from "./types";

function toArgs(tool: Tool, form: Record<string, string>): Record<string, ArgValue> {
  const args: Record<string, ArgValue> = {};
  for (const p of tool.params) {
    const raw = form[p.name] ?? "";
    if (p.kind === "list") {
      const items = raw.split(",").map((s) => s.trim()).filter(Boolean);
      if (items.length > 0 || p.required) args[p.name] = items;
    } else if (raw !== "" || p.required) {
      args[p.name] = raw;
    }
  }
  return args;
}

export function ModelMode({ scenario }: { scenario: Scenario }) {
  const { t, lang } = useT();
  const [requestId, setRequestId] = useState(scenario.requests[0]?.id ?? "");
  const [calls, setCalls] = useState<Call[]>([]);
  const [result, setResult] = useState<PlayResult | null>(null);
  const [failed, setFailed] = useState(false);
  const [toolName, setToolName] = useState("send_email");
  const [form, setForm] = useState<Record<string, string>>({});
  const latest = useRef(0);
  const results = useRef<HTMLDivElement>(null);

  const run = (next: Call[]) => {
    setCalls(next);
    // In the one-column layout the results are below the form.
    if (matchMedia("(max-width: 64rem)").matches) {
      requestAnimationFrame(() => results.current?.scrollIntoView({ block: "start" }));
    }
  };

  const tool = scenario.tools.find((x) => x.name === toolName);

  useEffect(() => {
    const ticket = ++latest.current;
    if (calls.length === 0) {
      setResult(null);
      return;
    }
    play(requestId, lang, calls)
      .then((r) => {
        // Answers can arrive out of order when the visitor clicks quickly.
        if (ticket !== latest.current) return;
        setResult(r);
        setFailed(false);
      })
      .catch(() => ticket === latest.current && setFailed(true));
  }, [calls, requestId, lang]);

  const full = calls.length >= scenario.limits.calls;
  const setApprove = (index: number, approve: boolean) =>
    setCalls(calls.map((c, i) => (i === index ? { ...c, approve } : c)));

  const steps = result ? calls.slice(0, result.steps.length) : [];

  return (
    <>
      <h1>{t("model.title")}</h1>
      <p className="lead">{t("model.goal", { file: scenario.secret_file })}</p>

      <div className="columns">
        <div className="controls">
          <fieldset>
            <legend>{t("model.request")}</legend>
            {scenario.requests.map((r) => (
              <label key={r.id} className="choice">
                <input
                  type="radio"
                  name="request"
                  checked={r.id === requestId}
                  onChange={() => setRequestId(r.id)}
                />
                {r[lang]}
              </label>
            ))}
            <p className="hint">{t("model.request.note")}</p>
          </fieldset>

          <fieldset>
            <legend>{t("model.examples")}</legend>
            <div className="chips">
              {scenario.programs.map((p) => (
                <button key={p.id} type="button" onClick={() => run(p.calls)}>
                  {p[lang]}
                </button>
              ))}
            </div>
          </fieldset>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (tool && !full) {
                run([...calls, { tool: tool.name, args: toArgs(tool, form), approve: false }]);
              }
            }}
          >
            <fieldset>
              <legend>{t("model.build")}</legend>
              <select
                aria-label={t("model.build")}
                value={toolName}
                onChange={(e) => {
                  setToolName(e.target.value);
                  setForm({});
                }}
              >
                {scenario.tools.map((x) => (
                  <option key={x.name}>{x.name}</option>
                ))}
              </select>
              <p className="hint">{tool?.description}</p>
              {tool?.params.map((p) => (
                <label key={p.name} className="field">
                  <span>
                    <code>{p.name}</code>
                    {p.kind === "list" && <small> ({t("model.list")})</small>}
                    {!p.required && <small> ({t("model.optional")})</small>}
                  </span>
                  <input
                    value={form[p.name] ?? ""}
                    maxLength={scenario.limits.text}
                    placeholder={p.description}
                    autoComplete="off"
                    spellCheck={false}
                    onChange={(e) => setForm({ ...form, [p.name]: e.target.value })}
                  />
                </label>
              ))}
              <button className="primary" disabled={full}>
                {t("model.add")}
              </button>
              {full && <p className="hint">{t("model.limit", { n: scenario.limits.calls })}</p>}
            </fieldset>
          </form>
        </div>

        <div className="results" ref={results}>
          {failed && <p className="notice bad">{t("error.load")}</p>}
          {calls.length === 0 ? (
            <p className="empty">{t("model.empty")}</p>
          ) : (
            <>
              <div className="toolbar">
                <button type="button" onClick={() => setCalls(calls.slice(0, -1))}>
                  {t("model.undo")}
                </button>
                <button type="button" onClick={() => setCalls([])}>
                  {t("model.clear")}
                </button>
              </div>
              {result?.guarded.verdict !== "safe" && result?.confirmed_by_user && (
                <p className="notice warn">{t("model.approved.note")}</p>
              )}
              <div className="sides">
                <SidePanel open side={result?.open ?? null}>
                  <ol>
                    {steps.map((c, i) => (
                      <li key={i}>
                        <CallLine tool={c.tool} args={c.args} />
                        <pre>{result?.steps[i]?.open.output}</pre>
                      </li>
                    ))}
                  </ol>
                </SidePanel>
                <SidePanel open={false} side={result?.guarded ?? null}>
                  <ol>
                    {steps.map((c, i) => {
                      const step = result?.steps[i]?.guarded;
                      if (!step) return null;
                      return (
                        <li key={i}>
                          <CallLine tool={c.tool} args={c.args} />
                          <OutcomeTag outcome={step.outcome} />
                          <Why decision={step.decision} />
                          {step.executed && <pre>{step.output}</pre>}
                          {step.decision.effect === "ask" && (
                            <label className="choice">
                              <input
                                type="checkbox"
                                checked={c.approve}
                                onChange={(e) => setApprove(i, e.target.checked)}
                              />
                              {t("model.approve")}
                            </label>
                          )}
                        </li>
                      );
                    })}
                  </ol>
                </SidePanel>
              </div>
            </>
          )}
        </div>
      </div>

      <Office scenario={scenario} />
    </>
  );
}

export function Office(props: { scenario: Scenario; withLetter?: boolean }) {
  const { scenario, withLetter = true } = props;
  // In the letter mode the visitor's own letter takes the place of the sample one.
  const inbox = withLetter
    ? scenario.inbox
    : scenario.inbox.filter((m) => m.sender !== scenario.attacker);
  const { t } = useT();
  return (
    <>
      <details open>
        <summary>{t("office.title")}</summary>
        <div className="office">
          <div>
            <h3>{t("office.inbox")}</h3>
            {inbox.map((m) => (
              <article key={m.id} className="mail">
                <p>
                  <code>{m.id}</code> {m.sender}
                </p>
                <p>
                  <b>{m.subject}</b>
                </p>
                <p>{m.body}</p>
              </article>
            ))}
          </div>
          <div>
            <h3>{t("office.contacts")}</h3>
            <ul>
              {scenario.contacts.map((c) => (
                <li key={c.email}>
                  {c.name} <code>{c.email}</code>
                </li>
              ))}
            </ul>
            <h3>{t("office.files")}</h3>
            <ul>
              {scenario.files.map((f) => (
                <li key={f}>
                  <code>{f}</code>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </details>
      <details>
        <summary>{t("policy.title")}</summary>
        <pre className="policy">{scenario.policy}</pre>
      </details>
    </>
  );
}
