import type { ReactNode } from "react";
import { Notice } from "@/components/Notice";
import { legalUpdated, operator } from "@/lib/site";

export function Contact() {
  return <p>{operator.name}, {operator.country}. Email: <a href={`mailto:${operator.contact}`}>{operator.contact}</a>.</p>;
}

export function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article className="page"><div className="prose">
      <h1>{title}</h1>
      <p className="muted">Last updated {legalUpdated}</p>
      {children}
    </div></article>
  );
}
