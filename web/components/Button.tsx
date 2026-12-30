import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "./Button.module.css";

type Look = { look?: "solid" | "line" };

export function Button({ look = "solid", ...rest }: Look & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" {...rest} className={`${styles.button} ${styles[look]}`} />;
}

export function ButtonLink({ look = "solid", href, children }: Look & { href: string; children: ReactNode }) {
  return (
    <Link href={href} className={`${styles.button} ${styles[look]}`}>
      {children}
    </Link>
  );
}
