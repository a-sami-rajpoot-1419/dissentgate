import { Familjen_Grotesk, Instrument_Sans } from "next/font/google";

// Downloaded while building and served by this site, so visitors never contact Google.
const heading = Familjen_Grotesk({ subsets: ["latin"], variable: "--font-heading" });
const text = Instrument_Sans({ subsets: ["latin"], variable: "--font-text" });

export const fontVariables = `${heading.variable} ${text.variable}`;
