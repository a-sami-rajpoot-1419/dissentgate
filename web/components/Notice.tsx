import type { ReactNode } from "react";
import styles from "./Notice.module.css";

export function Notice({ children, problem = false }: { children: ReactNode; problem?: boolean }) {
  return (
    <div className={`${styles.notice} ${problem ? styles.problem : ""}`} role={problem ? "alert" : undefined}>
      {children}
    </div>
  );
}
