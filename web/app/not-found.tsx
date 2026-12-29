import Link from "next/link";

export default function NotFound() {
  return (
    <div className="page prose">
      <h1>We couldn&rsquo;t find that page</h1>
      <p>The address may be wrong, or the page may have moved. <Link href="/">Go to the start page</Link>.</p>
    </div>
  );
}
