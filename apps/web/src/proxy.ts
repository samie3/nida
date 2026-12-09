import createMiddleware from "next-intl/middleware";
import { NextResponse, type NextRequest } from "next/server";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);
const PUBLIC_PAGES = ["login", "setup", "health"];
const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME ?? "nida_session";

/**
 * 1) Adds the locale prefix (/ar, /en).
 * 2) Sends visitors without a session cookie to the login page.
 *    (The API still checks every request; this is only for a smooth UX.)
 */
export default function proxy(req: NextRequest) {
  const [, maybeLocale, page] = req.nextUrl.pathname.split("/");
  const isLocale = (routing.locales as readonly string[]).includes(maybeLocale);
  if (isLocale && !PUBLIC_PAGES.includes(page ?? "") && !req.cookies.get(SESSION_COOKIE)) {
    const url = req.nextUrl.clone();
    url.pathname = `/${maybeLocale}/login`;
    url.search = "";
    return NextResponse.redirect(url);
  }
  return intl(req);
}

export const config = {
  // Everything except API proxy, Next internals and static files.
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
