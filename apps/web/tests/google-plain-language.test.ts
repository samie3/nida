import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

/**
 * Company users and company admins never see developer words (Client ID, Client secret, redirect URL,
 * Google Cloud) on the Google screen: only the platform owner gets the setup fields, behind a quiet
 * "advanced" link.
 */
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const src = readFileSync(join(ROOT, "src/components/google/google-tab.tsx"), "utf8");
const msgs = (l: string) => JSON.parse(readFileSync(join(ROOT, "messages/google", `${l}.json`), "utf8"));
const JARGON = /Client ID|Client secret|redirect|Google Cloud|OAuth|إعادة التوجيه|معرّف العميل|سرّ العميل|مفتاح/i;

test("the own-Google-project section is only for the platform owner, behind the advanced link", () => {
  assert.match(src, /data\.can_set_platform &&\s*\(advanced \|\| data\.own_client \?/);
  assert.doesNotMatch(src, /canAdmin && <OwnClientCard/);
});

test("companies see one plain sentence and no buttons when Google is not ready", () => {
  const card = src.slice(src.indexOf("function NotReadyCard"), src.indexOf("function ConnectCard"));
  const companyBranch = card.slice(card.indexOf("if (!status.can_set_platform)"), card.indexOf("return (\n    <Card>"));
  assert.match(companyBranch, /t\("simple"\)/);
  assert.doesNotMatch(companyBranch, /Button|Link/);
});

for (const l of ["ar", "en"]) {
  test(`${l}: messages companies can see carry no developer words`, () => {
    const m = msgs(l);
    const g = m.google;
    const shown = [
      g.notReady.simple,
      g.connect.askAdmin,
      g.account.reconnectNeeded,
      ...Object.values(g.status as Record<string, string>),
      ...Object.values(g.result.reasons as Record<string, string>),
      m.errors.google_not_configured,
    ];
    for (const s of shown) assert.doesNotMatch(s, JARGON, s);
  });
}

test("the not-ready sentence is the plain one", () => {
  assert.equal(msgs("ar").google.notReady.simple, "ربط Google غير مفعّل لحسابكم حاليًا. تواصل مع الدعم لتفعيله.");
});
