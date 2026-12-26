import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

/**
 * Numbers inside Arabic strings must render in Arabic digits (١٢ ثانية, not 12 ثانية).
 * next-intl prints a plain {n} placeholder with String(n), so a raw number shows Latin digits;
 * only ICU "#" inside plural is locale-formatted. These call sites must pass f.number(...).
 */
const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");

const SITES: [file: string, key: string][] = [
  ["components/calls/call-intelligence-panel.tsx", "instantSkipShort"],
  ["components/calls/call-intelligence-panel.tsx", "oneRingActiveShort"],
  ["components/calls/call-intelligence-panel.tsx", "smartHangupShort"],
  ["app/[locale]/(app)/calls/page.tsx", "pageOf"],
  ["components/agents/sections.tsx", "usingSome"],
  ["components/automations/shared.tsx", "delay.after"],
  ["components/workspace/knowledge.tsx", "previewHint"],
  ["components/workspace/magic-fill.tsx", "productsPicked"],
];

test("numbers passed into Arabic-text placeholders go through the locale number formatter", () => {
  for (const [file, key] of SITES) {
    const s = src(file);
    const calls = [...s.matchAll(new RegExp(`t\\("${key.replace(".", "\\.")}", \\{([^}]*)\\}`, "g"))].map((m) => m[1]);
    assert.ok(calls.length > 0, `${file}: no t("${key}") call found`);
    for (const args of calls) {
      for (const part of args.split(/,(?![^(]*\))/)) {
        const [name, value] = part.split(/:(.*)/s).map((x) => x?.trim());
        if (!value || name === "unit") continue;
        assert.match(value, /^(f|fmt)\.number\(/, `${file}: t("${key}") passes ${name}: ${value} unformatted`);
      }
    }
  }
});

test("the call-settings Arabic messages are plain placeholders (so they need formatting)", () => {
  const ar = JSON.parse(readFileSync(new URL("../messages/ar.json", import.meta.url), "utf8"));
  const find = (o: unknown, k: string): string | undefined => {
    if (!o || typeof o !== "object") return undefined;
    for (const [kk, v] of Object.entries(o)) {
      if (kk === k && typeof v === "string") return v;
      const r = find(v, k);
      if (r) return r;
    }
  };
  for (const k of ["instantSkipShort", "oneRingActiveShort", "smartHangupShort"]) {
    assert.match(find(ar, k) ?? "", /\{seconds\}/, k);
  }
});

test("ar-SA number formatting yields Arabic-Indic digits", () => {
  assert.equal(new Intl.NumberFormat("ar-SA").format(12), "١٢");
  assert.equal(new Intl.NumberFormat("ar-SA").format(30), "٣٠");
});
