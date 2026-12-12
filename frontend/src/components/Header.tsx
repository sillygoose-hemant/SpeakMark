import { useRef } from "react";
import { useTranslation } from "react-i18next";
import { setMode } from "../lib/actions";
import { useSession } from "../store/session";
import { useSettings } from "../store/settings";
import { useUi } from "../store/ui";
import { BotIcon, GearIcon, Logo, PeopleIcon } from "./icons";

export function SpeakerPill() {
  const { t } = useTranslation();
  const status = useSession((s) => s.status);
  const owner = useSession((s) => s.ownerLabel);
  const open = useUi((s) => s.open);
  const verified = status?.status === "verified";
  const label = verified ? t("pill.verified", { name: owner || t("pill.you") }) : t("pill.unknown");
  return (
    <button
      type="button"
      className={`pill ${verified ? "pill-ok" : "pill-grey"}`}
      onClick={() => open("status")}
      aria-label={t("pill.aria", { status: label })}
      data-testid="speaker-pill"
    >
      <span className="pill-dot" aria-hidden="true" />
      <span aria-live="polite">{label}</span>
    </button>
  );
}

export function ModeSwitch() {
  const { t } = useTranslation();
  const mode = useSession((s) => s.mode);
  return (
    <div className="mode-switch" role="radiogroup" aria-label={t("header.modeLabel")}>
      {(["people", "automated_system"] as const).map((m) => (
        <button
          key={m}
          type="button"
          role="radio"
          aria-checked={mode === m}
          className={mode === m ? "on" : ""}
          onClick={() => setMode(m)}
        >
          {m === "people" ? <PeopleIcon /> : <BotIcon />}
          <span>{t(`header.mode.${m}`)}</span>
        </button>
      ))}
    </div>
  );
}

export function Header() {
  const { t } = useTranslation();
  const open = useUi((s) => s.open);
  const mock = useSession((s) => s.mock);
  const taps = useRef<number[]>([]);

  // Five taps on the logo open the developer panel (brief §17).
  const onLogo = () => {
    const now = Date.now();
    taps.current = [...taps.current.filter((x) => now - x < 2000), now];
    if (taps.current.length >= 5) {
      taps.current = [];
      useSettings.getState().set({ dev: true });
      useUi.getState().set({ devOpen: true });
    }
  };

  return (
    <header className="app-header">
      <button type="button" className="logo" onClick={onLogo} aria-label={t("app.name")}>
        <Logo />
        <span className="logo-text">{t("app.name")}</span>
        {mock && <span className="demo-badge">{t("app.demo")}</span>}
      </button>
      <SpeakerPill />
      <ModeSwitch />
      <button
        type="button"
        className="icon-btn"
        onClick={() => open("settings")}
        aria-label={t("header.settings")}
        data-testid="open-settings"
      >
        <GearIcon />
      </button>
    </header>
  );
}
