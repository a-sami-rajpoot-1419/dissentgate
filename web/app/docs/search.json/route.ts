import { pages, read } from "@/lib/docs";

export const dynamic = "force-static";

/** Titles and headings only. The search box loads this once somebody uses it. */
export function GET() {
  return Response.json(
    pages.flatMap((page) => {
      const { title, headings } = read(page);
      const href = `/docs/${page.slug}`;
      return [
        { page: page.name, words: title, href },
        ...headings.map(({ words, id }) => ({ page: page.name, words, href: `${href}#${id}` })),
      ];
    }),
  );
}
