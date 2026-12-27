/** The riyal as said in everyday Saudi Arabic (not the formal "ر.س."). */
export const SAR_AR = "ريال";

/** Currency word for the screen's language: ريال on /ar, SAR on /en. Safe on server and client. */
export function sarUnit(locale: string): string {
  return locale === "ar" ? SAR_AR : "SAR";
}
