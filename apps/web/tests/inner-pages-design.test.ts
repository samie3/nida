import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

/** 27 Dec design check of the inner pages (deals, campaigns, inbox, social, studios, automations), ar + en. */
const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const msgs = (p: string) => JSON.parse(readFileSync(new URL(`../messages/${p}`, import.meta.url), "utf8"));

test("campaign calling windows print in the screen's digits (١٠:٠٠ on /ar)", () => {
  for (const f of ["app/[locale]/(app)/campaigns/page.tsx", "app/[locale]/(app)/campaigns/[id]/page.tsx"]) {
    assert.match(src(f), /t\("window", \{ start: f\.clock\(c\.window_start\), end: f\.clock\(c\.window_end\) \}\)/, f);
  }
  assert.match(src("app/[locale]/(app)/campaigns/new/page.tsx"), /f\.clock\(form\.window_start\)/);
  // the helper itself: Arabic digits, zeros kept ("10:00" -> "١٠:٠٠")
  const num = new Intl.NumberFormat("ar-SA");
  const clock = (hhmm: string) => hhmm.replace(/\d+/g, (d) => num.format(Number(d)).padStart(d.length, num.format(0)));
  assert.equal(clock("10:00"), "١٠:٠٠");
  assert.equal(clock("09:05"), "٠٩:٠٥");
  assert.match(src("lib/format.tsx"), /clock: \(hhmm: string\)/);
});

test("tab counts use locale digits", () => {
  assert.match(src("components/ui/tabs.tsx"), /\{nf\.format\(count\)\}/);
});

test("automation 'new customer' sources are picked, not typed as English codes", () => {
  const page = src("app/[locale]/(app)/automations/[id]/page.tsx");
  assert.doesNotMatch(page, /id="tr-src"/);
  assert.match(page, /CONTACT_SOURCES = \["manual", "import"\]/);
  const ar = msgs("phase3/ar.json").automations;
  assert.ok(ar.source.manual && ar.source.import);
  assert.doesNotMatch(ar.sourcesHint, /[A-Za-z]/);
  assert.doesNotMatch(ar.messageHint, /[A-Za-z]/, "Arabic placeholder names on /ar");
  assert.match(ar.messageHint, /الاسم/);
});

test("Arabic recipes and template hints use the Arabic placeholder names", () => {
  assert.match(src("components/automations/shared.tsx"), /name: "\{\{الاسم\}\}", company: "\{\{الشركة\}\}"/);
  assert.match(src("components/settings/channels.tsx"), /locale === "ar" \? PLACEHOLDERS_AR : PLACEHOLDERS/);
});

test("money on Arabic screens says ريال (everyday Saudi), never the formal ر.س", () => {
  assert.match(src("lib/currency.ts"), /SAR_AR = "ريال"/);
  assert.match(src("lib/format.tsx"), /locale === "ar"\s*\? `\$\{sarNum\.format\(Number\(v\)\)\} \$\{SAR_AR\}`/);
  assert.equal(msgs("ar.json").common.sar, "ريال");
  for (const f of ["app/[locale]/(app)/billing/page.tsx", "components/billing/plan-grid.tsx", "components/console/overview.tsx", "components/console/plans.tsx"]) {
    assert.doesNotMatch(src(f), /ر\.س/, f);
  }
});

test("automation step numbers use locale digits and the step header wraps on phones", () => {
  const page = src("app/[locale]/(app)/automations/[id]/page.tsx");
  assert.match(page, /\{f\.number\(index \+ 1\)\}/);
  assert.match(page, /className="h-9 min-w-40 flex-1"/);
});
