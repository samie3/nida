import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";

const src = (p: string) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("unknown addresses under /ar and /en show the branded, translated not-found screen", () => {
  const catchAll = "src/app/[locale]/[...rest]/page.tsx";
  assert.ok(existsSync(new URL(`../${catchAll}`, import.meta.url)));
  assert.match(src(catchAll), /notFound\(\)/);
  assert.match(src("src/app/[locale]/not-found.tsx"), /useTranslations\("common"\)/);
});

test("the public landing demo form never reads the signed-in company profile", () => {
  assert.match(src("src/components/site/demo-form.tsx"), /<PhoneInput[^>]*region="SA"/);
  assert.match(src("src/components/ui/phone-input.tsx"), /if \(fixed\) return;/);
});

test("the Render image bakes this service's public address, never nida.onrender.com", () => {
  const docker = src("../../deploy/render/Dockerfile");
  assert.match(docker, /RENDER_EXTERNAL_URL/);
  assert.doesNotMatch(docker, /NEXT_PUBLIC_SITE_URL=https:\/\/nida\.onrender\.com/);
});
