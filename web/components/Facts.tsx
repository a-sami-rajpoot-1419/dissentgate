/** Facts about a page for search engines, in the schema.org vocabulary. */
export function Facts({ facts }: { facts: Record<string, unknown> }) {
  const text = JSON.stringify({ "@context": "https://schema.org", ...facts }).replaceAll("<", "\\u003c");
  // biome-ignore lint/security/noDangerouslySetInnerHtml: our own facts, and no "<" can close the script early
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: text }} />;
}
