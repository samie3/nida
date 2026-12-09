import { getRequestConfig } from "next-intl/server";
import { hasLocale } from "next-intl";
import { brandName } from "@/config/brand";
import { routing } from "./routing";

type Messages = Record<string, unknown>;

/** Deep-merge message files so each area can keep its own file (fewer merge conflicts). */
function merge(target: Messages, source: Messages): Messages {
  for (const [k, v] of Object.entries(source)) {
    const cur = target[k];
    target[k] =
      v && typeof v === "object" && cur && typeof cur === "object"
        ? merge({ ...(cur as Messages) }, v as Messages)
        : v;
  }
  return target;
}

export default getRequestConfig(async ({ requestLocale }) => {
  const requested = await requestLocale;
  const locale = hasLocale(routing.locales, requested) ? requested : routing.defaultLocale;
  const base = (await import(`../../messages/${locale}.json`)).default as Messages;
  const site = (await import(`../../messages/site/${locale}.json`)).default as Messages;
  const account = (await import(`../../messages/account/${locale}.json`)).default as Messages;
  const messages = merge(merge({ ...base }, site), account);
  // The product name comes from src/config/brand.ts (single place to rename).
  messages.common = { ...(messages.common as Messages), appName: brandName(locale) };
  return { locale, timeZone: "Asia/Riyadh", messages };
});
