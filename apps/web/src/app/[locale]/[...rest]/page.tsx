import { notFound } from "next/navigation";

/**
 * Any address under /ar or /en that no page matches shows the branded, translated "page not found"
 * screen (app/[locale]/not-found.tsx) instead of Next's plain English 404.
 */
export default function CatchAll() {
  notFound();
}
