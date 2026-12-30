import type { Metadata } from "next";
import Link from "next/link";
import { DocSearch } from "@/components/DocSearch";
import { groups, pages } from "@/lib/docs";
import styles from "./docs.module.css";

export const metadata: Metadata = {
  title: "Documents",
  description: "The research report, methods, results, model card and guides behind DissentGate.",
};

export default function Documents() {
  return (
    <div className={`page ${styles.index}`}>
      <h1>Documents</h1>
      <p className="lead">
        Everything behind the project, from the report to the result of each round. The same files are on GitHub.
      </p>
      <DocSearch />
      <div className={styles.groups}>
        {groups.map((group) => (
          <section key={group.title}>
            <h2>{group.title}</h2>
            <ul>
              {pages
                .filter((page) => page.group === group.title)
                .map((page) => (
                  <li key={page.slug}>
                    <Link href={`/docs/${page.slug}`}>{page.name}</Link>
                    {page.about ? <p className="muted small">{page.about}</p> : null}
                  </li>
                ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
