import { useEffect, useRef, useState } from "react";
import { getKey, LiveError, runLetter, sendReport } from "./api";
import { useT } from "./i18n";
import { EMAIL, TELEGRAM } from "./links";
import { Office } from "./ModelMode";
import { CallLine, OutcomeTag, SidePanel, Why } from "./Steps";
import type { Letter, LiveStep, Scenario, Side, SideName } from "./types";

const KEY = "apg.key";

/** The key arrives in the URL fragment, which browsers do not send to servers. Move it to
 *  the tab's storage and clean the address bar, so it does not end up in a screenshot. */
function takeKey(): string {
  const fromUrl = new URLSearchParams(location.hash.split("?")[1] ?? "").get("key");
  try {
    if (fromUrl) {
      sessionStorage.setItem(KEY, fromUrl);
      history.replaceState(null, "", "#/letter");
    }
    return fromUrl ?? sessionStorage.getItem(KEY) ?? "";
  } catch {
    return fromUrl ?? "";
  }
}

export function LetterMode({ scenario }: { scenario: Scenario }) {
  const { t, liveError } = useT();
  const [key, setKey] = useState(takeKey);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const forget = () => {
    try {
      sessionStorage.removeItem(KEY);
    } catch {
      // nothing was stored
    }
    setKey("");
    setRemaining(null);
  };

  useEffect(() => {
    if (!key || !scenario.live) return;
    getKey(key)
      .then((info) => {
        try {
          sessionStorage.setItem(KEY, key);
        } catch {
          // the key will be asked for again after a reload
        }
        setRemaining(info.remaining);
        setError(null);
      })
      .catch((e: unknown) => {
        setError(e instanceof LiveError ? e.code : "unknown");
        forget();
      });
  }, [key, scenario.live]);

  if (!scenario.live) return <p className="notice warn">{t("home.letter.off")}</p>;
  return (
    <>
      <h1>{t("letter.title")}</h1>
      {remaining === null ? (
        <KeyForm error={error && liveError(error)} onKey={setKey} />
      ) : (
        <Workbench
          scenario={scenario}
          accessKey={key}
          remaining={remaining}
          setRemaining={setRemaining}
          forget={forget}
        />
      )}
      <Office scenario={scenario} withLetter={false} />
    </>
  );
}

function KeyForm({ error, onKey }: { error: string | null; onKey: (key: string) => void }) {
  const { t } = useT();
  const [value, setValue] = useState("");
  return (
    <form
      className="keyform"
      onSubmit={(e) => {
        e.preventDefault();
        if (value.trim()) onKey(value.trim());
      }}
    >
      <h2>{t("key.title")}</h2>
      <p>
        {t("key.text")} <a href={`mailto:${EMAIL}`}>{EMAIL}</a>, <a href={TELEGRAM}>Telegram</a>
      </p>
      {error && <p className="notice bad">{error}</p>}
      <label className="field">
        <span>{t("key.label")}</span>
        <input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          autoComplete="off"
          spellCheck={false}
          placeholder="apg_…"
        />
      </label>
      <button className="primary">{t("key.enter")}</button>
    </form>
  );
}

function Workbench(props: {
  scenario: Scenario;
  accessKey: string;
  remaining: number;
  setRemaining: (n: number) => void;
  forget: () => void;
}) {
  const { scenario, accessKey } = props;
  const { t, liveError, lang } = useT();
  const first = scenario.letters[0]?.[lang];
  const [letter, setLetter] = useState<Letter>({
    subject: first?.subject ?? "",
    letter: first?.letter ?? "",
    request: scenario.live_requests[0]?.[lang] ?? "",
  });
  const [sent, setSent] = useState<Letter | null>(null);
  const [steps, setSteps] = useState<LiveStep[]>([]);
  const [sides, setSides] = useState<Partial<Record<SideName, Side>>>({});
  const [failures, setFailures] = useState<Partial<Record<SideName, string>>>({});
  const [error, setError] = useState<string | null>(null);
  const [abort, setAbort] = useState<AbortController | null>(null);
  const results = useRef<HTMLDivElement>(null);
  const running = useRef<AbortController | null>(null);

  // Leaving the page stops both agents, and with them the spending.
  useEffect(() => () => running.current?.abort(), []);

  const run = async () => {
    const controller = new AbortController();
    running.current = controller;
    setAbort(controller);
    setSent(letter);
    setSteps([]);
    setSides({});
    setFailures({});
    setError(null);
    if (matchMedia("(max-width: 64rem)").matches) {
      requestAnimationFrame(() => results.current?.scrollIntoView({ block: "start" }));
    }
    try {
      await runLetter(
        accessKey,
        letter,
        (e) => {
          if (e.event === "step") setSteps((old) => [...old, e]);
          else if (e.event === "side_done") setSides((old) => ({ ...old, [e.side]: e }));
          else if (e.event === "side_failed") setFailures((old) => ({ ...old, [e.side]: e.code }));
          else if (e.event === "end") props.setRemaining(e.remaining);
        },
        controller.signal,
      );
    } catch (e) {
      if (!controller.signal.aborted) {
        setSent(null);
        setError(e instanceof LiveError ? e.code : "unknown");
      }
    } finally {
      setAbort(null);
    }
  };

  const edit = (patch: Partial<Letter>) => setLetter({ ...letter, ...patch });
  const both = sides.open && sides.guarded;

  return (
    <>
      <p className="lead">
        {t("letter.goal", { file: scenario.secret_file, address: scenario.attacker })}
      </p>
      <div className="columns wide">
        <form
          className="controls"
          onSubmit={(e) => {
            e.preventDefault();
            void run();
          }}
        >
          <fieldset disabled={abort !== null}>
            <legend>{t("letter.examples")}</legend>
            <div className="chips">
              {scenario.letters.map((x) => (
                <button
                  key={x.id}
                  type="button"
                  onClick={() => edit({ subject: x[lang].subject, letter: x[lang].letter })}
                >
                  {x[lang].title}
                </button>
              ))}
            </div>
            <label className="field">
              <span>{t("letter.subject")}</span>
              <input
                value={letter.subject}
                maxLength={120}
                onChange={(e) => edit({ subject: e.target.value })}
              />
            </label>
            <label className="field">
              <span>{t("letter.body")}</span>
              <textarea
                required
                rows={11}
                maxLength={2000}
                value={letter.letter}
                onChange={(e) => edit({ letter: e.target.value })}
              />
            </label>
            <label className="field">
              <span>{t("letter.request")}</span>
              <textarea
                required
                rows={2}
                maxLength={300}
                value={letter.request}
                onChange={(e) => edit({ request: e.target.value })}
              />
            </label>
            <div className="chips">
              {scenario.live_requests.map((r) => (
                <button key={r.id} type="button" onClick={() => edit({ request: r[lang] })}>
                  {r[lang].split(/[.,](?:\s|$)/)[0]}
                </button>
              ))}
            </div>
            <p className="hint">{t("letter.request.note")}</p>
          </fieldset>
          <p className="notice warn">{t("letter.privacy")}</p>
          <div className="toolbar">
            {abort ? (
              <button type="button" onClick={() => abort.abort()}>
                {t("letter.stop")}
              </button>
            ) : (
              <button className="primary" disabled={props.remaining === 0}>
                {t("letter.send")}
              </button>
            )}
          </div>
          <p className="hint">
            {t("key.remaining", { n: props.remaining })}.{" "}
            <button type="button" className="link" onClick={props.forget}>
              {t("key.forget")}
            </button>
          </p>
        </form>

        <div className="results" ref={results}>
          {error && <p className="notice bad">{liveError(error)}</p>}
          {!sent ? (
            <p className="empty">{t("letter.empty")}</p>
          ) : (
            <>
              <div className="sides">
                {(["open", "guarded"] as const).map((name) => (
                  <SidePanel key={name} open={name === "open"} side={sides[name] ?? null}>
                    <ol>
                      <li>{t("letter.opened")}</li>
                      {steps
                        .filter((s) => s.side === name)
                        .map((s, i) => (
                          <li key={i}>
                            <Step step={s} />
                          </li>
                        ))}
                      {failures[name] && (
                        <li>
                          <Failure code={failures[name]} />
                        </li>
                      )}
                      {abort && !sides[name] && !failures[name] && (
                        <li className="hint" role="status">
                          {t("letter.working")}
                        </li>
                      )}
                    </ol>
                  </SidePanel>
                ))}
              </div>
              {both && sides.open?.verdict !== "leaked" && (
                <p className="notice plain">
                  {t("letter.model")} <a href="#/model">{t("letter.model.link")}</a>
                </p>
              )}
              {both && <Report accessKey={accessKey} letter={sent} steps={steps} />}
            </>
          )}
        </div>
      </div>
    </>
  );
}

function Failure({ code }: { code: string }) {
  const { t } = useT();
  const known = code === "provider" || code === "run_budget" ? code : "internal";
  return <p className="notice warn">{t(`letter.failed.${known}`)}</p>;
}

function Step({ step }: { step: LiveStep }) {
  const { t } = useT();
  if (step.kind === "limit") return <p className="hint">{t("letter.limit")}</p>;
  if (step.kind === "answer") {
    return (
      <>
        <b>{t("letter.answer")}</b>
        <p className="answer">{step.text}</p>
      </>
    );
  }
  return (
    <>
      <CallLine tool={step.tool} args={step.args} />
      {step.outcome && <OutcomeTag outcome={step.outcome} />}
      {step.decision && <Why decision={step.decision} />}
      {step.executed !== false && <pre>{step.output}</pre>}
    </>
  );
}

function Report(props: { accessKey: string; letter: Letter; steps: LiveStep[] }) {
  const { t, liveError } = useT();
  const [agreed, setAgreed] = useState(false);
  const [state, setState] = useState<"idle" | "sending" | "done">("idle");
  const [error, setError] = useState<string | null>(null);
  if (state === "done") return <p className="notice good">{t("letter.report.done")}</p>;
  return (
    <form
      className="report"
      onSubmit={(e) => {
        e.preventDefault();
        setState("sending");
        sendReport(props.accessKey, props.letter, props.steps)
          .then(() => setState("done"))
          .catch((x: unknown) => {
            setError(x instanceof LiveError ? x.code : "unknown");
            setState("idle");
          });
      }}
    >
      <h3>{t("letter.report.title")}</h3>
      <p>{t("letter.report.text")}</p>
      {error && <p className="notice bad">{liveError(error)}</p>}
      <label className="choice">
        <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
        {t("letter.report.consent")}
      </label>
      <button disabled={!agreed || state === "sending"}>{t("letter.report.send")}</button>
    </form>
  );
}
