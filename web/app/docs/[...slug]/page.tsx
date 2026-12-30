import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { DocSearch } from "@/components/DocSearch";
import { Facts } from "@/components/Facts";
import { Markdown } from "@/components/Markdown";
import { author } from "@/lib/author";
import { groups, type Page, pages, read, source } from "@/lib/docs";
import styles from "../docs.module.css";

type Props = { params: Promise<{ slug: string[] }> };

// Every page is made while the site is built. Other addresses do not exist.
export const dynamicParams = false;
export const generateStaticParams = () => pages.map((page) => ({ slug: page.slug.split("/") }));

async function find({ params }: Props): Promise<Page> {
  const slug = (await params).slug.join("/");
  return pages.find((page) => page.slug === slug) ?? notFound();
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const page = await find(props);
  return {
    title: page.name,
    description: page.about ?? `${read(page).title}. A document of the DissentGate research project.`,
  };
}

export default async function Document(props: Props) {
  const page = await find(props);
  const { title, generated, body, headings } = read(page);
  const place = pages.indexOf(page);
  const [before, after] = [pages[place - 1], pages[place + 1]];
  const sections = headings.filter((heading) => heading.depth === 2);
  return (
    <div className={`page ${styles.layout}`}>
      <div className={styles.menu}>
        <DocSearch />
        <nav aria-label="Documents">
          {groups.map((group) => (
            <section key={group.title}>
              <h2>{group.title}</h2>
              <ul>
                {pages
                  .filter((other) => other.group === group.title)
                  .map((other) => (
                    <li key={other.slug}>
                      <Link href={`/docs/${other.slug}`} aria-current={other === page ? "page" : undefined}>
                        {other.name}
                      </Link>
                    </li>
                  ))}
              </ul>
            </section>
          ))}
        </nav>
      </div>
      <article className={styles.page}>
        <p className={styles.path}>
          <Link href="/docs">All documents</Link> / {page.group}
        </p>
        <h1>{title}</h1>
        <p className="muted small">
          {generated ? "Made by a program from the experiment record. " : ""}
          <a href={source(page.file)}>See this page on GitHub</a>
        </p>
        {sections.length > 2 ? (
          <nav className={styles.contents} aria-label="On this page">
            <h2>On this page</h2>
            <ul>
              {sections.map((section) => (
                <li key={section.id}>
                  <a href={`#${section.id}`}>{section.words}</a>
                </li>
              ))}
            </ul>
          </nav>
        ) : null}
        {page.slug === "report" ? (
          <Facts
            facts={{
              "@type": "Report",
              headline: title,
              author: { "@type": "Person", name: author.name, url: author.portfolio },
              license: "https://creativecommons.org/licenses/by/4.0/",
              inLanguage: "en",
            }}
          />
        ) : null}
        <Markdown tokens={body} file={page.file} />
        <nav className={styles.next} aria-label="Next and previous document">
          {before ? (
            <p>
              <span>Before</span>
              <Link href={`/docs/${before.slug}`}>{before.name}</Link>
            </p>
          ) : (
            <span />
          )}
          {after ? (
            <p>
              <span>Next</span>
              <Link href={`/docs/${after.slug}`}>{after.name}</Link>
            </p>
          ) : null}
        </nav>
      </article>
    </div>
  );
}
