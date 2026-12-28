import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

/** 28 Dec audit: no "coming soon" promises on screen, compact empty states, honest usage bars, 14 px cards. */
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");

function messageFiles(dir = "messages"): string[] {
  return readdirSync(join(ROOT, dir)).flatMap((f) => {
    const p = join(dir, f);
    return statSync(join(ROOT, p)).isDirectory() ? messageFiles(p) : p.endsWith(".json") ? [p] : [];
  });
}

function strings(v: unknown, out: string[] = []): string[] {
  if (typeof v === "string") out.push(v);
  else if (v && typeof v === "object") for (const x of Object.values(v)) strings(x, out);
  return out;
}

// Friendly closings to a customer ("we'll be in touch soon", "see you soon") are fine; a feature that is
// "coming soon" / "will be turned on soon" is a dead end for a paying business.
const SOON = /coming soon|available soon|will be (turned on|available|added) soon|سيتم تفعيله قريب|قريبًا جدًا|متاح قريب|ستتوفر قريب|سيتوفر قريب/i;

test("no screen text promises a feature 'soon'", () => {
  const hits = messageFiles().flatMap((f) => strings(JSON.parse(read(f))).filter((s) => SOON.test(s)).map((s) => `${f}: ${s}`));
  assert.deepEqual(hits, []);
});

test("cards use the 14 px radius from docs/DECISIONS.md", () => {
  assert.match(read("src/app/globals.css"), /--radius-card: 0\.875rem;/);
});

test("empty states are compact, with an even tighter variant inside cards", () => {
  const src = read("src/components/ui/empty-state.tsx");
  assert.match(src, /compact \? "gap-2 px-4 py-6" : "gap-3 px-6 py-10"/);
  assert.match(read("src/app/[locale]/(app)/billing/page.tsx"), /<EmptyState compact icon=\{Receipt\}/);
});

test("billing: a usage with no limit shows the number used and no empty bar", () => {
  const src = read("src/app/[locale]/(app)/billing/page.tsx");
  assert.match(src, /limit === null \? `\$\{fmt\.number\(used\)\} · \$\{t\("unlimited"\)\}`/);
  assert.match(src, /\{limit !== null && \(\s*<div className="h-2 overflow-hidden rounded-full/);
});

test("Arabic wording: live list 'refreshes' (not 'talks'), short consent filter", () => {
  const ar = JSON.parse(read("messages/ar.json"));
  const all = strings(ar);
  assert.ok(all.includes("يتجدّد كل بضع ثوانٍ"));
  assert.ok(!all.includes("يتحدث كل بضع ثوانٍ"));
  assert.ok(all.includes("كل الموافقات"));
});

// Every error code the API can send to a signed-in screen has plain text in both languages (no bare
// "something went wrong"). Machine-only codes (webhooks, internal workers, the SIM box) are left out.
const MACHINE_ONLY = new Set([
  "bad_box_token", "bad_json", "bad_payload", "bad_signature", "bad_sync_token", "invalid_signature",
  "verification_failed", "code", "invalid_link",
]);
const FILES = ["", "site", "account", "platform", "phase3", "google", "smart", "telephony", "ux", "simbox", "sync", "intg", "ui", "social"];
function merged(locale: string): Record<string, unknown> {
  const out: Record<string, Record<string, unknown>> = {};
  for (const f of FILES) {
    const m = JSON.parse(read(f ? `messages/${f}/${locale}.json` : `messages/${locale}.json`));
    for (const [k, v] of Object.entries(m)) out[k] = v && typeof v === "object" ? { ...(out[k] ?? {}), ...(v as object) } : (v as never);
  }
  return out;
}
function apiCodes(): string[] {
  const dir = join(ROOT, "../../services/api/app");
  const codes = new Set<string>();
  const walk = (d: string) => {
    for (const f of readdirSync(d)) {
      const p = join(d, f);
      if (statSync(p).isDirectory()) walk(p);
      else if (f.endsWith(".py") && !f.startsWith("internal")) {
        for (const m of readFileSync(p, "utf8").matchAll(/HTTPException\(([^()]*(?:\([^()]*\))?[^()]*)\)/g))
          for (const c of m[1].matchAll(/"([a-z][a-z0-9_]{2,})"/g)) codes.add(c[1]);
      }
    }
  };
  try {
    walk(dir);
  } catch {
    return []; // web-only checkout: nothing to compare
  }
  return [...codes].filter((c) => !MACHINE_ONLY.has(c));
}

for (const l of ["ar", "en"]) {
  test(`${l}: every API error code a screen can get has its own plain sentence`, () => {
    const errors = merged(l).errors as Record<string, string>;
    const missing = apiCodes().filter((c) => !(c in errors) && !c.startsWith("google_") && !c.startsWith("social_") && !c.startsWith("sync_"));
    // google_*, social_* and sync_* are translated on their own screens' message files.
    assert.deepEqual(missing.sort(), []);
  });
}
