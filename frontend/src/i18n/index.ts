import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import deDE from "./locales/de-DE.json";
import enGB from "./locales/en-GB.json";
import enIN from "./locales/en-IN.json";
import enUS from "./locales/en-US.json";

export const LOCALES = ["en-GB", "en-US", "en-IN", "de-DE"] as const;
export type Locale = (typeof LOCALES)[number];

type Tree = { [key: string]: string | string[] | Tree };

/** en-US and en-IN only list strings that differ from en-GB; merge them over the base. */
export function deepMerge(base: Tree, over: Tree): Tree {
  const out: Tree = { ...base };
  for (const [k, v] of Object.entries(over)) {
    const b = base[k];
    out[k] =
      v &&
      typeof v === "object" &&
      !Array.isArray(v) &&
      b &&
      typeof b === "object" &&
      !Array.isArray(b)
        ? deepMerge(b, v)
        : v;
  }
  return out;
}

export const resources: Record<Locale, Tree> = {
  "en-GB": enGB as Tree,
  "en-US": deepMerge(enGB as Tree, enUS as Tree),
  "en-IN": deepMerge(enGB as Tree, enIN as Tree),
  "de-DE": deDE as Tree,
};

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

void i18n.use(initReactI18next).init({
  resources: Object.fromEntries(
    Object.entries(resources).map(([lng, tree]) => [lng, { translation: tree }]),
  ),
  lng: "en-GB",
  fallbackLng: "en-GB",
  returnObjects: true,
  interpolation: { escapeValue: false },
});

export default i18n;
