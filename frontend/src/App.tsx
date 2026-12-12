import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { DevPanel } from "./components/DevPanel";
import { Confetti, GoalBar } from "./components/GoalBar";
import { Enrollment } from "./components/Enrollment";
import { GoalSheet } from "./components/GoalSheet";
import { Header } from "./components/Header";
import { IntroSheet } from "./components/IntroSheet";
import { MicBar } from "./components/MicBar";
import { Onboarding } from "./components/Onboarding";
import { HeardBar, OptionGrid } from "./components/OptionGrid";
import { PartnerPanel } from "./components/PartnerView";
import { QuickPhrases } from "./components/QuickPhrases";
import { SettingsSheet } from "./components/SettingsSheet";
import { ShowCard } from "./components/ShowCard";
import { SignIn } from "./components/SignIn";
import { StatusSheet } from "./components/StatusSheet";
import { TextBox } from "./components/TextBox";
import { Toolbar } from "./components/Toolbar";
import { Transcript } from "./components/Transcript";
import { capture } from "./audio/capture";
import i18n from "./i18n";
import { introduce, joinIn, selectOption, toggleMic } from "./lib/actions";
import { api, type Me } from "./lib/api";
import { showOfflineStarters } from "./lib/offline";
import { useSession } from "./store/session";
import { applyAppearance, useSettings } from "./store/settings";
import { useUi } from "./store/ui";
import type { OptionKey } from "./types/ws";
import { client } from "./ws/client";

const KEYS: Record<string, OptionKey> = { a: "A", k: "K", m: "M", u: "U" };

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

/** Keyboard: A/K/M/U choose, Space = mic, J = join in, I = introduce, Esc = close (§18). */
function useShortcuts() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const ui = useUi.getState();
      if (e.key === "Escape") {
        if (ui.sheet) {
          e.preventDefault();
          ui.close();
        }
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target) || ui.sheet) return;
      const k = e.key.toLowerCase();
      if (KEYS[k]) {
        e.preventDefault();
        selectOption(KEYS[k], "key");
      } else if (e.key === " ") {
        if ((e.target as HTMLElement)?.tagName === "BUTTON") return; // let buttons click
        e.preventDefault();
        toggleMic();
      } else if (k === "j") {
        e.preventDefault();
        joinIn();
      } else if (k === "i") {
        e.preventDefault();
        introduce();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

function Banners() {
  const { t } = useTranslation();
  const connection = useSession((s) => s.connection);
  const error = useSession((s) => s.error);
  const usage = useSession((s) => s.usageRemaining);
  const [visibleError, setVisibleError] = useState<typeof error>(null);
  useEffect(() => {
    if (!error) return;
    setVisibleError(error);
    const id = window.setTimeout(() => setVisibleError(null), 5000);
    return () => window.clearTimeout(id);
  }, [error]);
  return (
    <div className="banners" aria-live="assertive">
      {connection === "closed" && <p className="banner">{t("errors.reconnecting")}</p>}
      {connection === "offline" && <p className="banner">{t("errors.offline")}</p>}
      {usage !== null && usage <= 0 && <p className="banner">{t("errors.usageLimit")}</p>}
      {visibleError && (
        <p className="banner banner-error" role="alert">
          {t(`errors.code.${visibleError.code}`, { defaultValue: visibleError.message })}
        </p>
      )}
    </div>
  );
}

function Conversation() {
  const sheet = useUi((s) => s.sheet);
  const partner = useUi((s) => s.partnerView);
  const devOpen = useUi((s) => s.devOpen);
  const locale = useSettings((s) => s.locale);
  useShortcuts();

  useEffect(() => {
    client.onSpeakingChange = (speaking) => capture.setSpeaking(speaking);
    client.onDisconnected = () => {
      const s = useSession.getState();
      if (!s.options || s.options.chosen) showOfflineStarters();
    };
    client.connect();
    return () => {
      client.close();
      void capture.stop();
    };
  }, []);

  useEffect(() => {
    void i18n.changeLanguage(locale);
  }, [locale]);

  return (
    <div className={`app ${partner ? "partner-on" : ""} ${devOpen ? "dev-on" : ""}`}>
      {partner && <PartnerPanel />}
      <div className="shell">
        <Header />
        <Banners />
        <GoalBar />
        <main className="body">
          <div className="convo">
            <Transcript />
          </div>
          <div className="controls">
            <HeardBar />
            <OptionGrid />
            <Toolbar />
            <QuickPhrases />
            <TextBox />
            <MicBar />
          </div>
        </main>
      </div>
      {devOpen && <DevPanel />}
      {sheet === "settings" && <SettingsSheet />}
      {sheet === "status" && <StatusSheet />}
      {sheet === "intro" && <IntroSheet />}
      {sheet === "goal" && <GoalSheet />}
      {sheet === "show" && <ShowCard />}
      <Confetti />
    </div>
  );
}

export default function App() {
  const settings = useSettings();
  const [me, setMe] = useState<Me | null>(null);
  const enrolling = useUi((s) => s.enrolling);
  const setUi = useUi((s) => s.set);

  useEffect(() => {
    applyAppearance(settings);
  }, [settings]);

  useEffect(() => {
    if (new URLSearchParams(location.search).has("dev")) {
      useSettings.getState().set({ dev: true });
    }
    useUi.getState().set({ devOpen: useSettings.getState().dev });
    api
      .get<Me>("/api/auth/me")
      .then(setMe)
      .catch(() => {
        // Offline at start-up: open the conversation screen with offline helpers.
        setMe({ signed_in: true, user_id: null, email: null, auth_required: false });
        showOfflineStarters();
      });
  }, []);

  if (me === null) return null;
  if (me.auth_required && !me.signed_in) {
    return <SignIn onDone={() => api.get<Me>("/api/auth/me").then(setMe)} />;
  }
  if (!settings.onboarded) return <Onboarding onEnroll={() => setUi({ enrolling: true })} />;
  if (enrolling) return <Enrollment onDone={() => setUi({ enrolling: false })} />;
  return <Conversation />;
}
