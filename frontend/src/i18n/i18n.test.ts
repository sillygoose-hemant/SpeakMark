import { describe, expect, it } from "vitest";
import { LOCALES, resources } from "./index";

function keys(tree: unknown, prefix = ""): string[] {
  if (!tree || typeof tree !== "object" || Array.isArray(tree)) return [prefix];
  return Object.entries(tree).flatMap(([k, v]) => keys(v, prefix ? `${prefix}.${k}` : k));
}

describe("i18n resources", () => {
  const base = new Set(keys(resources["en-GB"]));

  it.each(LOCALES)("%s has every key that en-GB has", (locale) => {
    const own = new Set(keys(resources[locale]));
    const missing = [...base].filter((k) => !own.has(k));
    expect(missing).toEqual([]);
  });

  it("de-DE has no keys that en-GB lacks", () => {
    const extra = keys(resources["de-DE"]).filter((k) => !base.has(k));
    expect(extra).toEqual([]);
  });
});
