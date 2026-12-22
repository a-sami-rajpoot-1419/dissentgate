"use client";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <>
      <h1>Something went wrong</h1>
      <p>This page didn&rsquo;t load.{error.digest ? ` Reference: ${error.digest}` : ""}</p>
      <button type="button" onClick={reset}>Try again</button>
    </>
  );
}
