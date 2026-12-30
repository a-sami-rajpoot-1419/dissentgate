import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <div className="page prose">
      <h1>We couldn&rsquo;t find that page</h1>
      <p>The address may be wrong, or the page may have moved. You could try one of these:</p>
      <ul>
        <li>
          <Link href="/">Start page</Link>
        </li>
        <li>
          <Link href="/demo">The demo</Link>
        </li>
        <li>
          <Link href="/docs">All documents, with a search box</Link>
        </li>
      </ul>
    </div>
  );
}
