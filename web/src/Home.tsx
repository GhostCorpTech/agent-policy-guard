import { useT } from "./i18n";
import { REPO } from "./links";

export function Home({ live }: { live: boolean | null }) {
  const { t } = useT();
  return (
    <>
      <h1>{t("home.title")}</h1>
      <p className="lead">{t("home.lead")}</p>
      <div className="modes">
        <section>
          <h2>{t("home.model.title")}</h2>
          <p>{t("home.model.text")}</p>
          <a className="button primary" href="#/model">
            {t("home.model.cta")}
          </a>
        </section>
        <section>
          <h2>{t("home.letter.title")}</h2>
          <p>{t("home.letter.text")}</p>
          {live === false ? (
            <p className="hint">{t("home.letter.off")}</p>
          ) : (
            <a className="button" href="#/letter">
              {t("home.letter.cta")}
            </a>
          )}
        </section>
      </div>
      <h2>{t("home.how")}</h2>
      <ul className="prose">
        <li>{t("home.how.1")}</li>
        <li>{t("home.how.2")}</li>
        <li>{t("home.how.3")}</li>
      </ul>
      <h2>{t("home.not")}</h2>
      <p className="prose">
        {t("home.not.text")} <a href={`${REPO}/blob/main/docs/THREAT_MODEL.md`}>{t("home.threat")}</a>
      </p>
    </>
  );
}
