import { ImageResponse } from "next/og";

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

/** The picture shown when somebody shares a link. The colours are those of globals.css. */
export function shareImage(first: string, second: string) {
  return new ImageResponse(
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        width: "100%",
        height: "100%",
        padding: 80,
        background: "#0b2327",
        color: "#e7f0ec",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 28, fontSize: 44 }}>
        <svg width="96" height="96" viewBox="0 0 32 32" fill="none">
          <path d="M11 5v22M27 5v22" stroke="#e7f0ec" strokeWidth="2.6" strokeLinecap="round" />
          <path d="M11 18 24 8" stroke="#e9e27a" strokeWidth="2.6" strokeLinecap="round" />
          <circle cx="4.5" cy="23" r="2.6" fill="#e9e27a" />
          <circle cx="19" cy="23" r="2.6" fill="#e7f0ec" />
        </svg>
        DissentGate
      </div>
      <div style={{ display: "flex", flexDirection: "column", fontSize: 88, lineHeight: 1.1, letterSpacing: -3 }}>
        <span>{first}</span>
        <span style={{ color: "#e9e27a" }}>{second}</span>
      </div>
    </div>,
    size,
  );
}
