import { useState } from "react";
import { useTranslation } from "react-i18next";
import { LOCALES, type Locale } from "../i18n";
import { useSettings } from "../store/settings";
import { Logo } from "./icons";
import { changeLocale, ProfileEditor } from "./SettingsSheet";

type Step = "consent" | "language" | "profile" | "voice";
const STEPS: Step[] = ["consent", "language", "profile", "voice"];

/** First-run setup (brief §4): consent, language, profile, then voice enrollment or later. */
export function Onboarding({ onEnroll }: { onEnroll: () => void }) {
  const { t } = useTranslation();
  const [step, setStep] = useState<Step>("consent");
  const [agreed, setAgreed] = useState(false);
  const locale = useSettings((s) => s.locale);
  const set = useSettings((s) => s.set);
  const idx = STEPS.indexOf(step);
  const next = () => (idx < STEPS.length - 1 ? setStep(STEPS[idx + 1]) : set({ onboarded: true }));

  return (
    <main className="onboarding" data-testid="onboarding">
      <div className="onboarding-card">
        <div className="onboarding-brand">
          <Logo size={44} />
          <span>{t("app.name")}</span>
        </div>
        <p className="muted">{t("onboarding.stepOf", { n: idx + 1, total: STEPS.length })}</p>

        {step === "consent" && (
          <section className="stack">
            <h1>{t("onboarding.consent.title")}</h1>
            <p>{t("app.tagline")}</p>
            <ul className="consent-list">
              {(t("onboarding.consent.points", { returnObjects: true }) as string[]).map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
            <p className="notice">{t("safety.emergency")}</p>
            <p className="muted">{t("safety.phoneCalls")}</p>
            <label className="toggle">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
                data-testid="consent-check"
              />
              <span>{t("onboarding.consent.agree")}</span>
            </label>
            <button
              type="button"
              className="btn btn-primary btn-big"
              disabled={!agreed}
              onClick={next}
              data-testid="consent-continue"
            >
              {t("common.continue")}
            </button>
          </section>
        )}

        {step === "language" && (
          <section className="stack">
            <h1>{t("onboarding.language.title")}</h1>
            <div className="radio-col" role="radiogroup">
              {LOCALES.map((l) => (
                <label key={l} className={`radio ${l === locale ? "on" : ""}`}>
                  <input
                    type="radio"
                    name="ob-locale"
                    checked={l === locale}
                    onChange={() => changeLocale(l as Locale)}
                  />
                  {t(`locales.${l}`)}
                </label>
              ))}
            </div>
            <button type="button" className="btn btn-primary btn-big" onClick={next}>
              {t("common.continue")}
            </button>
          </section>
        )}

        {step === "profile" && (
          <section className="stack">
            <h1>{t("onboarding.profile.title")}</h1>
            <p className="muted">{t("onboarding.profile.hint")}</p>
            <ProfileEditor onSaved={next} />
            <button type="button" className="link-btn" onClick={next}>
              {t("common.skip")}
            </button>
          </section>
        )}

        {step === "voice" && (
          <section className="stack">
            <h1>{t("onboarding.voice.title")}</h1>
            <p>{t("onboarding.voice.body")}</p>
            <button
              type="button"
              className="btn btn-primary btn-big"
              onClick={() => {
                set({ onboarded: true });
                onEnroll();
              }}
            >
              {t("onboarding.voice.start")}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={next}
              data-testid="onboarding-later"
            >
              {t("onboarding.voice.later")}
            </button>
          </section>
        )}
      </div>
    </main>
  );
}
