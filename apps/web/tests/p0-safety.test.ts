import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

/** P0 safety (28 Dec): no one-ring mode, full ring time, polite hang-up off by default, campaign review
 *  instead of resting SIMs, blocked SIM shown with "Check again". Screen text stays plain. */
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const json = (p: string) => JSON.parse(read(p));

function files(dir: string, ext: string[]): string[] {
  return readdirSync(join(ROOT, dir)).flatMap((f) => {
    const p = join(dir, f);
    return statSync(join(ROOT, p)).isDirectory() ? files(p, ext) : ext.some((e) => p.endsWith(e)) ? [p] : [];
  });
}

test("no one-ring mode anywhere on screen or in the code", () => {
  const hits = [...files("src", [".ts", ".tsx"]), ...files("messages", [".json"])].filter((f) =>
    /one_ring|oneRing|modeOneRing|رنة واحدة|one-ring/i.test(read(f)),
  );
  assert.deepEqual(hits, []);
});

test("ring time input is 25 to 60 seconds (45 by default)", () => {
  const src = read("src/components/calls/call-intelligence-panel.tsx");
  assert.match(src, /min=\{25\}\s+max=\{60\}/);
  assert.match(src, /Math\.max\(25, Math\.min\(60, Number\(e\.target\.value\) \|\| 45\)\)/);
  assert.doesNotMatch(src, /offtopic_strike_limit|offtopicStrikes/);
});

test("polite hang-up texts say it is off by default and always says goodbye", () => {
  for (const l of ["en", "ar"]) {
    const ci = json(`messages/${l}.json`).callIntel;
    assert.ok(ci.smartHangupDesc.length > 20);
    assert.match(ci.smartHangupDesc, l === "en" ? /Off by default.*goodbye/ : /مطفأ افتراضياً.*يودّع/);
  }
});

test("no wording about hiding from the carrier or looking like an auto-dialer", () => {
  const bad = /auto-?dialer|before (the )?carriers? flag|so the carrier doesn't block|rest sims|حتى لا يحظرها|قبل أن يحظرها|إراحة الشرائح/i;
  const hits = files("messages", [".json"]).filter((f) => bad.test(read(f)));
  hits.push(...files("src", [".ts", ".tsx"]).filter((f) => bad.test(read(f))));
  assert.deepEqual(hits, []);
});

test("campaign pause reasons and the blocked SIM have plain text in both languages", () => {
  for (const l of ["en", "ar"]) {
    const m = json(`messages/${l}.json`);
    const tel = json(`messages/telephony/${l}.json`);
    assert.ok(m.campaigns.pausedReason.low_answer_rate && m.campaigns.pausedReason.too_many_errors);
    assert.ok(m.errors.number_on_a_call && m.errors.line_blocked);
    assert.ok(tel.phones.reputation.blocked && tel.phones.reputation.checkAgain);
    assert.ok(tel.phones.incidents.kinds.sim_restricted && tel.phones.incidents.kinds.campaign_review);
    assert.equal(tel.phones.protection.restHours, undefined);
  }
  const phones = read("src/app/[locale]/(app)/phones/page.tsx");
  assert.match(phones, /line\.restricted/);
  assert.doesNotMatch(phones, /line\.resting/);
});
