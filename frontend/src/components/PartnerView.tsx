import { useTranslation } from "react-i18next";
import { useSession } from "../store/session";

/** Tablet lying on a table: the half facing the other people, rotated 180° (brief §5). */
export function PartnerPanel() {
  const { t } = useTranslation();
  const text = useSession((s) => s.lastSpoken);
  const speaking = useSession((s) => s.speaking);
  return (
    <section className="partner-panel" aria-label={t("partner.label")} data-testid="partner-panel">
      <p className={`partner-text ${speaking ? "live" : ""}`}>{text ?? t("partner.waiting")}</p>
    </section>
  );
}
