import { useEffect, useState } from "react";
import { getScenario } from "./api";
import { Home } from "./Home";
import { LangContext, useT } from "./i18n";
import { EMAIL, REPO, SITE, TELEGRAM } from "./links";
import { LetterMode } from "./LetterMode";
import { ModelMode } from "./ModelMode";
import type { Lang, Scenario } from "./types";

function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // private mode: the choice lasts until the page is closed
  }
}

const route = () => location.hash.replace(/^#\/?/, "").split("?")[0] ?? "";

export function App() {
  const [lang, setLang] = useState<Lang>(stored("apg.lang") === "ru" ? "ru" : "en");
  const [page, setPage] = useState(route);

  useEffect(() => {
    const onHash = () => {
      setPage(route());
      window.scrollTo(0, 0);
    };
    addEventListener("hashchange", onHash);
    return () => removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    store("apg.lang", lang);
  }, [lang]);

  return (
    <LangContext value={lang}>
      <Header page={page} lang={lang} setLang={setLang} />
      <main>
        <Page page={page} />
      </main>
      <Footer />
    </LangContext>
  );
}

function Page({ page }: { page: string }) {
  const { t } = useT();
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    getScenario()
      .then(setScenario)
      .catch(() => setFailed(true));
  }, []);
  if (page !== "model" && page !== "letter") return <Home live={scenario?.live ?? null} />;
  if (failed) return <p className="notice bad">{t("error.load")}</p>;
  if (!scenario) return null;
  return page === "model" ? <ModelMode scenario={scenario} /> : <LetterMode scenario={scenario} />;
}

function Header(props: { page: string; lang: Lang; setLang: (lang: Lang) => void }) {
  const { t } = useT();
  const [dark, setDark] = useState(() => {
    const theme = document.documentElement.dataset.theme;
    return theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  });
  const toggle = () => {
    const theme = dark ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    store("apg.theme", theme);
    setDark(!dark);
  };
  const link = (page: string, text: string) => (
    <a href={`#/${page}`} aria-current={props.page === page ? "page" : undefined}>
      {text}
    </a>
  );
  return (
    <header className="top">
      <a className="brand" href="#/">
        agent-policy-guard
      </a>
      <nav>
        {link("", t("nav.home"))}
        {link("model", t("nav.model"))}
        {link("letter", t("nav.letter"))}
      </nav>
      <div className="switches">
        <button type="button" onClick={() => props.setLang(props.lang === "en" ? "ru" : "en")}>
          {props.lang === "en" ? "Русский" : "English"}
        </button>
        <button type="button" onClick={toggle}>
          {t(dark ? "theme.light" : "theme.dark")}
        </button>
      </div>
    </header>
  );
}

function Footer() {
  const { t } = useT();
  return (
    <footer>
      <a href={SITE}>© 2026 GhostCorp</a>
      <a href={REPO}>{t("footer.source")}</a>
      <a href={`mailto:${EMAIL}`}>{EMAIL}</a>
      <a href={TELEGRAM}>Telegram</a>
    </footer>
  );
}
