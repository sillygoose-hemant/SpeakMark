import { useTranslation } from "react-i18next";
import { reverify, toggleMic } from "../lib/actions";
import { useSession } from "../store/session";
import { useUi } from "../store/ui";
import { Sheet } from "./Sheet";

export function StatusSheet() {
  const { t, i18n } = useTranslation();
  const close = useUi((s) => s.close);
  const status = useSession((s) => s.status);
  const owner = useSession((s) => s.ownerLabel);
  const verified = status?.status === "verified";
  const rv = useSession((s) => s.reverify);
  const micOn = useSession((s) => s.micOn);
  const time = (sec: number | null | undefined) =>
    sec ? new Date(sec * 1000).toLocaleTimeString(i18n.language) : t("status.never");
  const fmt = (n: number | null | undefined) =>
    n == null ? "—" : n.toLocaleString(i18n.language, { maximumFractionDigits: 2 });
  const enabled = ["voiceSelect", "listenMe", "personal", "preferences", "voice"] as const;
  return (
    <Sheet title={t("status.title")} onClose={close} testId="status-sheet">
      <p className={`status-big ${verified ? "ok" : "grey"}`}>
        <span className="pill-dot" aria-hidden="true" />
        {verified ? t("status.verified", { name: owner }) : t("status.unknown")}
      </p>
      {!verified && status?.reason && (
        <p className="muted">{t(`status.reason.${status.reason}`)}</p>
      )}
      <dl className="facts">
        <dt>{t("status.lastScore")}</dt>
        <dd>{fmt(status?.score)}</dd>
        <dt>{t("status.threshold")}</dt>
        <dd>{fmt(status?.threshold)}</dd>
        <dt>{t("status.lastVerified")}</dt>
        <dd>{time(status?.last_verified)}</dd>
        <dt>{t("status.streak")}</dt>
        <dd>{status?.streak ?? 0}</dd>
      </dl>
      <h3>{t("status.enabledTitle")}</h3>
      <ul className="enabled-list">
        {enabled.map((k) => (
          <li key={k} className={verified ? "on" : "off"}>
            <span aria-hidden="true">{verified ? "✓" : "–"}</span> {t(`status.enabled.${k}`)}
            <span className="sr-only">{verified ? t("status.on") : t("status.off")}</span>
          </li>
        ))}
      </ul>
      {!verified && <p className="muted">{t("status.greyNote")}</p>}
      {status?.has_profile ? (
        <>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              if (!micOn) toggleMic(true);
              reverify();
            }}
            disabled={rv?.active}
            data-testid="reverify"
          >
            {rv?.active ? t("status.reverifyListening") : t("status.reverify")}
          </button>
          {rv && !rv.active && rv.passed !== null && (
            <p role="status">
              {rv.passed ? t("status.reverifyPassed") : t("status.reverifyFailed")}
            </p>
          )}
        </>
      ) : (
        <>
          <p className="muted">{t("status.notEnrolled")}</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              close();
              useUi.getState().set({ enrolling: true });
            }}
          >
            {t("onboarding.voice.start")}
          </button>
        </>
      )}
    </Sheet>
  );
}
