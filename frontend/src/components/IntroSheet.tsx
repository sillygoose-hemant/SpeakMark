import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { introduce } from "../lib/actions";
import { api, type Intros } from "../lib/api";
import { useSettings } from "../store/settings";
import { useUi } from "../store/ui";
import type { IntroVersion } from "../types/ws";
import { Sheet } from "./Sheet";

export const INTRO_VERSIONS: IntroVersion[] = ["short", "standard", "first_meeting"];

export function useIntros(): [Intros | null, (i: Intros) => void] {
  const locale = useSettings((s) => s.locale);
  const [intros, setIntros] = useState<Intros | null>(null);
  useEffect(() => {
    api
      .get<Intros>(`/api/introductions?locale=${locale}`)
      .then(setIntros)
      .catch(() => setIntros(null));
  }, [locale]);
  return [intros, setIntros];
}

export function IntroSheet() {
  const { t } = useTranslation();
  const close = useUi((s) => s.close);
  const show = useUi((s) => s.show);
  const current = useSettings((s) => s.introVersion);
  const set = useSettings((s) => s.set);
  const [intros] = useIntros();
  return (
    <Sheet title={t("intro.title")} onClose={close} testId="intro-sheet">
      <ul className="intro-list">
        {INTRO_VERSIONS.map((v) => (
          <li key={v} className={v === current ? "current" : ""}>
            <h3>{t(`intro.version.${v}`)}</h3>
            <p>{intros?.[v] ?? "…"}</p>
            <div className="row">
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  set({ introVersion: v });
                  introduce(v);
                  close();
                  if (intros?.[v]) show(intros[v], true);
                }}
              >
                {t("intro.speak")}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                aria-pressed={v === current}
                onClick={() => set({ introVersion: v })}
              >
                {v === current ? t("intro.isDefault") : t("intro.makeDefault")}
              </button>
            </div>
          </li>
        ))}
      </ul>
      <p className="muted">{t("intro.editHint")}</p>
    </Sheet>
  );
}
