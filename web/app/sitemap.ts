import type { MetadataRoute } from "next";
import { pages } from "@/lib/docs";
import { legalPages, siteUrl } from "@/lib/site";

/** Empty until launch, because a sitemap needs the public address. */
export default function sitemap(): MetadataRoute.Sitemap {
  const address = siteUrl;
  if (!address) return [];
  const paths = [
    "/",
    "/demo",
    "/findings",
    "/benchmarks",
    "/research",
    "/docs",
    "/about",
    ...pages.map((page) => `/docs/${page.slug}`),
    ...legalPages.map((page) => page.href),
  ];
  return paths.map((path) => ({ url: new URL(path, address).href }));
}
