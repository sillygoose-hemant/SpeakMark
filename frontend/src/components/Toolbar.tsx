import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { endConversation, introduce, joinIn } from "../lib/actions";
import { useSession } from "../store/session";
import { useUi } from "../store/ui";
import { ChatPlusIcon, StopIcon, TabletIcon, WaveIcon } from "./icons";

const LONG_PRESS_MS = 550;

export function IntroduceButton({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const open = useUi((s) => s.open);
  const timer = useRef<number | undefined>(undefined);
  const long = useRef(false);

  const down = () => {
    long.current = false;
    timer.current = window.setTimeout(() => {
      long.current = true;
      open("intro");
    }, LONG_PRESS_MS);
  };
  const up = () => window.clearTimeout(timer.current);

  return (
    <div className={`split-btn ${className}`}>
      <button
        type="button"
        className="tool-btn"
        onPointerDown={down}
        onPointerUp={up}
        onPointerLeave={up}
        onContextMenu={(e) => {
          e.preventDefault();
          open("intro");
        }}
        onClick={() => {
          if (!long.current) introduce();
        }}
        aria-keyshortcuts="i"
        data-testid="introduce"
      >
        <WaveIcon /> <span>{t("toolbar.introduce")}</span>
      </button>
      <button
        type="button"
        className="tool-btn tool-more"
        onClick={() => open("intro")}
        aria-label={t("toolbar.chooseIntro")}
      >
        ▾
      </button>
    </div>
  );
}

export function Toolbar() {
  const { t } = useTranslation();
  const pulse = useSession((s) => s.pulseJoin);
  const turns = useSession((s) => s.turns.length);
  const partner = useUi((s) => s.partnerView);
  const setUi = useUi((s) => s.set);
  const [pulsing, setPulsing] = useState(false);

  useEffect(() => {
    if (!pulse) return;
    setPulsing(true);
    const id = window.setTimeout(() => setPulsing(false), 1600);
    return () => window.clearTimeout(id);
  }, [pulse]);

  return (
    <div className="toolbar" role="toolbar" aria-label={t("toolbar.label")}>
      <IntroduceButton />
      <button
        type="button"
        className={`tool-btn tool-join ${pulsing ? "pulse" : ""}`}
        onClick={joinIn}
        aria-keyshortcuts="j"
        data-testid="join-in"
      >
        <ChatPlusIcon /> <span>{t("toolbar.joinIn")}</span>
      </button>
      <button
        type="button"
        className="tool-btn tool-partner"
        aria-pressed={partner}
        onClick={() => setUi({ partnerView: !partner })}
      >
        <TabletIcon /> <span>{t("toolbar.partnerView")}</span>
      </button>
      {turns > 0 && (
        <button
          type="button"
          className="tool-btn tool-end"
          onClick={() => {
            if (window.confirm(t("toolbar.endConfirm"))) endConversation();
          }}
          aria-label={t("toolbar.end")}
        >
          <StopIcon />
        </button>
      )}
    </div>
  );
}
