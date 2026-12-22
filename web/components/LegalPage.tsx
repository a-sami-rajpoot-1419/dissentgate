import type { ReactNode } from "react";
import { legalUpdated, operator, repository } from "@/lib/site";

export function Contact() {
  return operator ? (
    <p>{operator.name}, {operator.country}. Contact: {operator.contact}.</p>
  ) : (
    <p>
      The operator&rsquo;s name, country and contact address will be added before launch. Until then,
      use the <a href={`${repository}/issues`}>public issue tracker</a>. Do not post personal
      information there.
    </p>
  );
}

export function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article>
      <h1>{title}</h1>
      <p className="muted">Last updated {legalUpdated}</p>
      {operator ? null : (
        <p className="notice"><strong>Draft.</strong> This page is not final and the site has not launched.</p>
      )}
      {children}
    </article>
  );
}
