import { useTranslation } from "react-i18next";
import { sayText } from "../lib/actions";
import { useSession } from "../store/session";
import { MAX_QUICK_PHRASES, useSettings } from "../store/settings";

export function useQuickPhrases(): string[] {
  const { t } = useTranslation();
  const custom = useSettings((s) => s.quickPhrases);
  const mode = useSession((s) => s.mode);
  if (custom && custom.length) return custom.slice(0, MAX_QUICK_PHRASES);
  const base = t("phrases.defaults", { returnObjects: true }) as string[];
  const extra = mode === "automated_system" ? [t("phrases.automated")] : [];
  return [...extra, ...base].slice(0, MAX_QUICK_PHRASES);
}

export function QuickPhrases() {
  const { t } = useTranslation();
  const phrases = useQuickPhrases();
  return (
    <nav className="phrases" aria-label={t("phrases.label")}>
      <ul>
        {phrases.map((p) => (
          <li key={p}>
            <button type="button" className="chip" onClick={() => sayText(p, "quick")}>
              {p}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
