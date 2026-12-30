"use client";

import Link from "next/link";
import { useId, useRef, useState } from "react";
import { type Entry, search } from "@/lib/search";
import styles from "./DocSearch.module.css";

export function DocSearch() {
  const id = useId();
  const [entries, setEntries] = useState<Entry[]>();
  const [typed, setTyped] = useState("");
  const [failed, setFailed] = useState(false);
  const loading = useRef(false);

  async function load() {
    if (entries || loading.current) return;
    loading.current = true;
    setFailed(false);
    try {
      const answer = await fetch("/docs/search.json");
      if (!answer.ok) throw new Error(`status ${answer.status}`);
      setEntries((await answer.json()) as Entry[]);
    } catch (error) {
      console.error("search list did not load", error);
      setFailed(true);
    } finally {
      loading.current = false;
    }
  }

  const found = entries ? search(entries, typed) : [];
  const asked = typed.trim() !== "";
  return (
    <search className={styles.search}>
      <label htmlFor={id}>Search titles and headings</label>
      <input
        id={id}
        type="search"
        autoComplete="off"
        value={typed}
        onFocus={load}
        onChange={(event) => {
          setTyped(event.target.value);
          void load();
        }}
      />
      <p role="status" className={asked && (failed || (entries && found.length === 0)) ? "muted small" : "hidden-text"}>
        {!asked
          ? ""
          : failed
            ? "The search list didn't load. Type again to retry."
            : !entries
              ? "Loading"
              : found.length === 0
                ? "No heading has these words."
                : `${found.length} found`}
      </p>
      {asked && found.length > 0 ? (
        <ul>
          {found.map((entry) => (
            <li key={entry.href}>
              <Link href={entry.href} onClick={() => setTyped("")}>
                {entry.words}
                <span>{entry.page}</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </search>
  );
}
