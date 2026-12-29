type Operator = { name: string; country: string; contact: string };

/** Supplied by the owner before launch. While null, legal pages say they are drafts. */
export const operator: Operator | null = null as Operator | null;

export const repository = "https://github.com/a-sami-rajpoot-1419/dissentgate";
export const resultPage = (name: string) => `${repository}/blob/main/docs/results/${name}.md`;
export const legalUpdated = "23 December 2026";

export const legalPages = [
  { href: "/terms", label: "Terms" },
  { href: "/privacy", label: "Privacy" },
  { href: "/cookies", label: "Cookies" },
  { href: "/data-credits", label: "Data credits" },
] as const;
