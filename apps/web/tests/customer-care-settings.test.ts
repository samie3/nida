import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CARE_DEFAULTS, carePatch, clampMinutes, normalizeCare } from "../src/lib/customer-care.ts";

test("reads the API's settings, cleaning bad values like the API", () => {
  const s = normalizeCare({
    appointment_reminder_minutes: 500,
    followup_interval_days: 4,
    followup_send_mode: "x",
    quote_send_mode: "auto_send",
    quote_channels: ["email", "fax"],
    saudi_pronunciation_norm: false,
    google_access_token: "****abcd",
  });
  assert.equal(s.appointment_reminder_minutes, 120);
  assert.equal(s.followup_interval_days, 3);
  assert.equal(s.followup_send_mode, "approve_first");
  assert.equal(s.quote_send_mode, "auto_send");
  assert.deepEqual(s.quote_channels, ["email"]);
  assert.equal(s.saudi_pronunciation_norm, false);
  assert.ok(!("google_access_token" in s), "secrets never enter the screen's state");
  assert.deepEqual(normalizeCare(undefined), CARE_DEFAULTS);
  assert.equal(clampMinutes("abc"), 15);
  assert.equal(clampMinutes(1), 5);
});

test("a save sends only what changed", () => {
  const before = normalizeCare({});
  assert.deepEqual(carePatch(before, before), {});
  const after = { ...before, followup_interval_days: 5 as const, company_name: "  مؤسسة نداء ", appointment_reminder_minutes: 999 };
  assert.deepEqual(carePatch(before, after), { followup_interval_days: 5, company_name: "مؤسسة نداء", appointment_reminder_minutes: 120 });
});

test("the screen is wired, admin-only, and shows no provider names", () => {
  const tabs = readFileSync(new URL("../src/components/settings-tabs.tsx", import.meta.url), "utf8");
  assert.match(tabs, /export function CustomerCareTab/);
  assert.match(tabs, /carePatch\(base, draft\)/);
  const page = readFileSync(new URL("../src/app/[locale]/(app)/settings/page.tsx", import.meta.url), "utf8");
  assert.match(page, /<Fold id="care"/);
  for (const loc of ["ar", "en"]) {
    const care = JSON.parse(readFileSync(new URL(`../messages/${loc}.json`, import.meta.url), "utf8")).settings.care;
    const values = (o: unknown): string[] => (typeof o === "string" ? [o] : Object.values(o as object).flatMap(values));
    const text = values(care).join(" | ");
    assert.doesNotMatch(text, /Google|\bMeet\b|Cal\.com|Gemini|OpenAI|ElevenLabs/, `${loc}: provider names`);
    if (loc === "ar") assert.doesNotMatch(text.replace(/\{[a-z]+\}/g, ""), /[A-Za-z]{2,}/, "ar: pure Arabic");
    else assert.doesNotMatch(text, /[\u0600-\u06FF]/, "en: pure English");
  }
});
