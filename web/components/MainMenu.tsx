"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  ["/demo", "Demo"],
  ["/findings", "Findings"],
  ["/benchmarks", "Benchmarks"],
  ["/research", "Research"],
  ["/docs", "Documents"],
  ["/about", "About"],
] as const;

export function MainMenu() {
  const here = usePathname();
  return (
    <nav aria-label="Main">
      {links.map(([href, name]) => (
        <Link
          key={href}
          href={href}
          aria-current={here === href ? "page" : here.startsWith(`${href}/`) ? "true" : undefined}
        >
          {name}
        </Link>
      ))}
    </nav>
  );
}
