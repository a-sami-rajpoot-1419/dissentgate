import { author } from "./author.ts";

/** Who runs the site, as named on the legal pages. */
export const operator = { name: author.name, country: "Pakistan", contact: author.email };
/** The owner approves the legal text. Until then those pages say that they are drafts. */
export const legalApproved = false;
export const legalUpdated = "30 December 2026";

/** The public address, set at launch only. Without it, search engines are asked to stay away. */
export const siteUrl = process.env.SITE_URL ? new URL(process.env.SITE_URL) : null;

export const repository = "https://github.com/a-sami-rajpoot-1419/dissentgate";
export const resultPage = (name: string) => `/docs/results/${name}`;

export const legalPages = [
  { href: "/terms", label: "Terms" },
  { href: "/privacy", label: "Privacy" },
  { href: "/cookies", label: "Cookies" },
  { href: "/data-credits", label: "Data credits" },
] as const;
