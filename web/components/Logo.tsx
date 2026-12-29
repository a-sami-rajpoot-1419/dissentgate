/** A gate with its bar lifted: one payment waiting, one let through. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M11 5v22M27 5v22" stroke="var(--text)" strokeWidth="2.6" strokeLinecap="round" />
      <path d="M11 18 24 8" stroke="var(--accent)" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="4.5" cy="23" r="2.6" fill="var(--accent)" />
      <circle cx="19" cy="23" r="2.6" fill="var(--text)" />
    </svg>
  );
}
