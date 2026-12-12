import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { levels } from "../audio/levels";
import { setListen, stopSpeaking, toggleMic } from "../lib/actions";
import { micState, useSession } from "../store/session";
import { MicIcon, MicOffIcon, StopIcon } from "./icons";

function Waveform({ active }: { active: boolean }) {
  const bars = useRef<HTMLSpanElement[]>([]);
  useEffect(() => {
    if (!active) return;
    let raf = 0;
    const loop = () => {
      const lv = levels.value;
      bars.current.forEach((el, i) => {
        if (!el) return;
        const wobble = levels.live ? lv * (0.6 + 0.4 * Math.sin(Date.now() / 90 + i)) : 0;
        el.style.setProperty("--h", String(Math.max(0.12, Math.min(1, wobble))));
      });
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [active]);
  return (
    <span className={`waveform ${active ? "on" : ""}`} aria-hidden="true">
      {Array.from({ length: 7 }, (_, i) => (
        <span
          key={i}
          ref={(el) => void (bars.current[i] = el!)}
          style={{ animationDelay: `${i * 90}ms` }}
        />
      ))}
    </span>
  );
}

function Switch({
  label,
  on,
  onChange,
}: {
  label: string;
  on: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      className="switch"
      onClick={() => onChange(!on)}
    >
      <span className="switch-track" aria-hidden="true">
        <span className="switch-thumb" />
      </span>
      <span className="switch-label">{label}</span>
    </button>
  );
}

export function MicBar() {
  const { t } = useTranslation();
  const state = useSession(micState);
  const others = useSession((s) => s.listenOthers);
  const me = useSession((s) => s.listenMe);
  const verified = useSession((s) => s.status?.status === "verified");
  const speaking = state === "speaking";

  return (
    <div className={`mic-bar mic-${state}`}>
      <Switch label={t("toolbar.listenOthers")} on={others} onChange={(v) => setListen(v, me)} />
      <div className="mic-center">
        <button
          type="button"
          className="mic-btn"
          onClick={() => (speaking ? stopSpeaking() : toggleMic())}
          aria-pressed={state !== "off" && !speaking}
          aria-label={
            speaking ? t("mic.stop") : state === "off" ? t("mic.turnOn") : t("mic.turnOff")
          }
          aria-keyshortcuts="Space"
          data-testid="mic"
        >
          {speaking ? <StopIcon /> : state === "off" ? <MicOffIcon /> : <MicIcon />}
          <Waveform active={state !== "off"} />
        </button>
        <span className="mic-state" aria-live="polite" data-testid="mic-state">
          {t(`mic.state.${state}`)}
        </span>
      </div>
      <div className="switch-wrap">
        <Switch label={t("toolbar.listenMe")} on={me} onChange={(v) => setListen(others, v)} />
        {me && !verified && <span className="switch-note">{t("toolbar.listenMeGrey")}</span>}
      </div>
    </div>
  );
}
