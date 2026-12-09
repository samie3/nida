import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

/** Every UI string must exist in both Arabic and English. */
function keys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" ? keys(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

const load = (l: string) => JSON.parse(readFileSync(new URL(`../messages/${l}.json`, import.meta.url), "utf8"));

test("ar and en have the same message keys", () => {
  const ar = new Set(keys(load("ar")));
  const en = new Set(keys(load("en")));
  assert.deepEqual([...ar].filter((k) => !en.has(k)), [], "missing in en");
  assert.deepEqual([...en].filter((k) => !ar.has(k)), [], "missing in ar");
});

test("no empty strings", () => {
  for (const l of ["ar", "en"]) {
    for (const k of keys(load(l))) {
      const v = k.split(".").reduce((o: any, p) => o[p], load(l)); // eslint-disable-line @typescript-eslint/no-explicit-any
      assert.ok(String(v).trim().length > 0, `${l}:${k} is empty`);
    }
  }
});
