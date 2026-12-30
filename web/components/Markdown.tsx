import Link from "next/link";
import { Fragment, type ReactNode } from "react";
import type { Token, Tokens } from "marked";
import { DataTable } from "@/components/DataTable";
import { Diagram } from "@/components/Diagram";
import { Notice } from "@/components/Notice";
import { anchor, plain, target } from "@/lib/docs";
import styles from "./Markdown.module.css";

const LONG = 70; // characters from which a table cell gets room to breathe

/** Turns a document into our own components. It never writes raw HTML into the page. */
export function Markdown({ tokens, file }: { tokens: Token[]; file: string }) {
  let section = "";
  let boxes = 0;
  return (
    <div className={styles.text}>
      {tokens.map((token, i) => {
        if (token.type === "heading") section = plain((token as Tokens.Heading).tokens);
        if (token.type === "table" || token.type === "code") boxes += 1;
        return <Block key={i} token={token} file={file} name={`${section || "Start"}, box ${boxes}`} />;
      })}
    </div>
  );
}

function Block({ token, file, name }: { token: Token; file: string; name: string }): ReactNode {
  const inner = (tokens: Token[] | undefined) => <Words tokens={tokens} file={file} />;
  switch (token.type) {
    case "space":
      return null;
    case "heading": {
      const { depth, tokens } = token as Tokens.Heading;
      const Tag = `h${depth}` as "h2" | "h3" | "h4";
      const words = plain(tokens);
      return (
        <Tag id={anchor(words)}>
          {inner(tokens)}
          <a className={styles.anchor} href={`#${anchor(words)}`} aria-label={`Link to ${words}`}>
            #
          </a>
        </Tag>
      );
    }
    case "paragraph":
      return <p>{inner(token.tokens)}</p>;
    case "text":
      return inner(token.tokens ?? [token]);
    case "list": {
      const { ordered, start, items } = token as Tokens.List;
      const rows = items.map((item, i) => (
        <li key={i} className={item.task ? styles.task : undefined}>
          {item.tokens.map((part, j) => (
            <Block key={j} token={part} file={file} name={name} />
          ))}
        </li>
      ));
      return ordered ? <ol start={Number(start) || 1}>{rows}</ol> : <ul>{rows}</ul>;
    }
    case "checkbox":
      return <span className={styles.check}>{token.checked ? "Done: " : "To do: "}</span>;
    case "blockquote":
      return (
        <Notice>
          {(token.tokens ?? []).map((part, i) => (
            <Block key={i} token={part} file={file} name={name} />
          ))}
        </Notice>
      );
    case "code":
      return token.lang === "mermaid" ? (
        <Diagram code={token.text} />
      ) : (
        <pre
          className={styles.code}
          tabIndex={0}
          role="region"
          aria-label={`${token.lang === "bash" ? "Command" : "Example"}: ${name}`}
        >
          <code>{token.text}</code>
        </pre>
      );
    case "table": {
      const { header, rows } = token as Tokens.Table;
      const cell = ({ text, tokens }: Tokens.TableCell) => {
        const look = text.length > LONG ? styles.long : /^\d{4}-\d\d-\d\d$/.test(text) ? styles.date : undefined;
        return look ? <span className={look}>{inner(tokens)}</span> : inner(tokens);
      };
      return (
        <DataTable
          label={`Table: ${name}`}
          head={header.map((c) => (c.text ? inner(c.tokens) : null))}
          rows={rows.map((row) => row.map(cell))}
        />
      );
    }
    default:
      throw new Error(`${file}: the site cannot show "${token.type}" yet`);
  }
}

function Words({ tokens, file }: { tokens: Token[] | undefined; file: string }): ReactNode {
  return tokens?.map((token, i) => {
    // biome-ignore lint/correctness/useJsxKeyInIterable: every case below puts it inside an element with a key
    const inner = <Words tokens={"tokens" in token ? token.tokens : undefined} file={file} />;
    switch (token.type) {
      case "text":
        return <Fragment key={i}>{"tokens" in token && token.tokens ? inner : token.text}</Fragment>;
      case "escape":
        return <Fragment key={i}>{token.text}</Fragment>;
      case "strong":
        return <strong key={i}>{inner}</strong>;
      case "em":
        return <em key={i}>{inner}</em>;
      case "codespan":
        return <code key={i}>{token.text}</code>;
      case "br":
        return <br key={i} />;
      case "link": {
        const href = target(file, token.href);
        return href.startsWith("/") ? (
          <Link key={i} href={href}>
            {inner}
          </Link>
        ) : (
          <a key={i} href={href}>
            {inner}
          </a>
        );
      }
      default:
        throw new Error(`${file}: the site cannot show "${token.type}" yet`);
    }
  });
}
