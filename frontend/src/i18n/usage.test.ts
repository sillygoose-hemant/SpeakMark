import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { resources } from "./index";

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory()
      ? files(p)
      : /\.tsx?$/.test(f) && !/\.test\./.test(f)
        ? [p]
        : [];
  });
}

function has(tree: unknown, key: string): boolean {
  let node: unknown = tree;
  for (const part of key.split(".")) {
    if (!node || typeof node !== "object" || !(part in node)) return false;
    node = (node as Record<string, unknown>)[part];
  }
  return true;
}

describe("i18n keys used in code", () => {
  it("exist in en-GB (static t('...') calls)", () => {
    const src = join(__dirname, "..");
    const missing: string[] = [];
    for (const f of files(src)) {
      for (const m of readFileSync(f, "utf8").matchAll(/\bt\(\s*"([a-zA-Z0-9_.]+)"/g)) {
        if (!has(resources["en-GB"], m[1])) missing.push(`${m[1]} (${f.split("/src/")[1]})`);
      }
    }
    expect(missing).toEqual([]);
  });
});
