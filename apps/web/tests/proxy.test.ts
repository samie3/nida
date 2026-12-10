import assert from "node:assert/strict";
import { test } from "node:test";
// The API proxy must forward Range so the call-recording player can seek (HTTP 206).
import { GET } from "../src/app/api/[...path]/route.ts";

test("proxy forwards range and keeps content-length/content-range for audio", async () => {
  const seen: { url: string; headers: Headers }[] = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    seen.push({ url, headers: new Headers(init.headers) });
    return new Response(new Uint8Array(10), {
      status: 206,
      headers: { "content-type": "audio/wav", "content-length": "10", "content-range": "bytes 0-9/1000", "accept-ranges": "bytes" },
    });
  }) as typeof fetch;
  try {
    const req = {
      method: "GET",
      headers: new Headers({ range: "bytes=0-9", cookie: "nida_session=x", host: "evil" }),
      nextUrl: { search: "" },
    };
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const res = await GET(req as any, { params: Promise.resolve({ path: ["calls", "abc", "recording"] }) });
    assert.equal(res.status, 206);
    assert.equal(res.headers.get("content-range"), "bytes 0-9/1000");
    assert.equal(res.headers.get("content-length"), "10");
    assert.equal(seen[0].headers.get("range"), "bytes=0-9");
    assert.equal(seen[0].headers.get("host"), null);
    assert.match(seen[0].url, /\/calls\/abc\/recording$/);
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("proxy refuses path traversal", async () => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const res = await GET({ method: "GET", headers: new Headers(), nextUrl: { search: "" } } as any, { params: Promise.resolve({ path: ["..", "x"] }) });
  assert.equal(res.status, 400);
});
