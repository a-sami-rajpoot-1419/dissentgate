"use client";

import "./globals.css";

/** Shown when even the frame of the site fails, so it uses none of our own parts. */
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body>
        <title>Something went wrong | DissentGate</title>
        <main className="page prose">
          <h1>Something went wrong</h1>
          <p>The site didn&rsquo;t load.{error.digest ? ` Reference: ${error.digest}` : ""}</p>
          <p>
            <button type="button" onClick={reset} style={{ color: "var(--ground)" }}>
              Try again
            </button>
          </p>
        </main>
      </body>
    </html>
  );
}
