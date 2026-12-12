import { create } from "zustand";
import { persist } from "zustand/middleware";
import { isLocale, type Locale } from "../i18n";
import type { IntroVersion } from "../types/ws";

export const THEMES = ["sunrise", "ocean", "berry", "lagoon", "midnight", "contrast"] as const;
export type Theme = (typeof THEMES)[number];
export const SIZES = ["normal", "large", "xlarge"] as const;
export type TextSize = (typeof SIZES)[number];

export interface SettingsState {
  onboarded: boolean;
  locale: Locale;
  theme: Theme;
  textSize: TextSize;
  reduceMotion: boolean;
  formality: "formal" | "casual";
  length: "short" | "fuller";
  floorPhraseFirst: boolean;
  learnPreferences: boolean;
  adaptTemplates: boolean;
  voice: string | null;
  micDeviceId: string | null;
  introVersion: IntroVersion;
  quickPhrases: string[] | null; // null = localized defaults
  dev: boolean;
  set: (patch: Partial<Omit<SettingsState, "set">>) => void;
}

function initialLocale(): Locale {
  const nav = typeof navigator !== "undefined" ? navigator.language : "en-GB";
  if (isLocale(nav)) return nav;
  if (nav.startsWith("de")) return "de-DE";
  if (nav === "en-US") return "en-US";
  return "en-GB";
}

export const MAX_QUICK_PHRASES = 8;

export const useSettings = create<SettingsState>()(
  persist(
    (set) => ({
      onboarded: false,
      locale: initialLocale(),
      theme: "sunrise",
      textSize: "normal",
      reduceMotion: false,
      formality: "casual",
      length: "short",
      floorPhraseFirst: true,
      learnPreferences: true,
      adaptTemplates: false,
      voice: null,
      micDeviceId: null,
      introVersion: "standard",
      quickPhrases: null,
      dev: false,
      set: (patch) => set(patch),
    }),
    { name: "speakmark.settings", version: 1 },
  ),
);

/** Apply theme, size and motion to <html>. */
export function applyAppearance(
  s: Pick<SettingsState, "theme" | "textSize" | "reduceMotion" | "locale">,
) {
  const root = document.documentElement;
  root.dataset.theme = s.theme;
  root.dataset.size = s.textSize;
  if (s.reduceMotion) root.dataset.motion = "reduced";
  else delete root.dataset.motion;
  root.lang = s.locale;
  const meta = document.querySelector('meta[name="theme-color"]');
  const colours: Record<Theme, string> = {
    sunrise: "#ff5a3c",
    ocean: "#0061ff",
    berry: "#d61f8a",
    lagoon: "#0f3b48",
    midnight: "#1d2b6b",
    contrast: "#000000",
  };
  meta?.setAttribute("content", colours[s.theme]);
}
