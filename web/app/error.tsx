"use client";

import { Button } from "@/components/Button";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="page prose">
      <h1>Something went wrong</h1>
      <p>This page didn&rsquo;t load.{error.digest ? ` Reference: ${error.digest}` : ""}</p>
      <p>
        <Button onClick={reset}>Try again</Button>
      </p>
    </div>
  );
}
