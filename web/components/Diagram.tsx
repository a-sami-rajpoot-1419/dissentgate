import type { ReactNode } from "react";
import styles from "./Diagram.module.css";

/**
 * GitHub draws the diagrams from the text in the documents. Here they are drawn by hand to fit a
 * phone. A browser test checks that both hold the same words.
 */
const drawings: Record<string, { height: number; draw: ReactNode }> = {
  "How the final model judges a payment": { height: 560, draw: <FinalModel /> },
  "The whole system": { height: 548, draw: <WholeSystem /> },
  "What happens to one payment": { height: 436, draw: <OnePayment /> },
  "The system as first planned": { height: 356, draw: <FirstPlan /> },
};

export function Diagram({ code }: { code: string }) {
  const title = code.match(/accTitle: (.+)/)?.[1] ?? "";
  const about = code.match(/accDescr: (.+)/)?.[1];
  const drawing = drawings[title];
  if (!drawing || !about) throw new Error(`no drawing for the diagram "${title}"`);
  return (
    <figure className={styles.figure}>
      <svg viewBox={`0 0 400 ${drawing.height}`} role="img" aria-label={`${title}. ${about}`}>
        <defs>
          <marker
            id="tip"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="7"
            markerHeight="7"
            orient="auto-start-reverse"
          >
            <path d="M0 0 8 4 0 8Z" className={styles.tip} />
          </marker>
        </defs>
        {drawing.draw}
      </svg>
      <figcaption>{title}</figcaption>
    </figure>
  );
}

type Look = "plain" | "accent" | "approve" | "ask" | "block";
const LINE = 17;

function Words({
  x,
  y,
  lines,
  end = false,
  start = false,
}: {
  x: number;
  y: number;
  lines: string[];
  end?: boolean;
  start?: boolean;
}) {
  const top = y - ((lines.length - 1) * LINE) / 2;
  return (
    <text textAnchor={end ? "end" : start ? "start" : "middle"}>
      {lines.map((line, i) => (
        <tspan key={line} x={x} y={top + i * LINE} dominantBaseline="central">
          {line}
        </tspan>
      ))}
    </text>
  );
}

/** A box around its middle point. */
function Box({
  x,
  y,
  w,
  h = 40,
  lines,
  look = "plain",
}: {
  x: number;
  y: number;
  w: number;
  h?: number;
  lines: string[];
  look?: Look;
}) {
  return (
    <g className={styles[look]}>
      <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx="5" />
      <Words x={x} y={y} lines={lines} />
    </g>
  );
}

const Arrow = ({ d, dashed = false }: { d: string; dashed?: boolean }) => (
  <path d={d} className={dashed ? styles.dashed : styles.arrow} markerEnd="url(#tip)" />
);

function FinalModel() {
  return (
    <>
      <Arrow d="M95 48V84" />
      <Arrow d="M95 138V174" />
      <Arrow d="M170 28H205V258" />
      <Arrow d="M305 138V258" />
      <Arrow d="M380 28H392V286H322" />
      <Arrow d="M205 314V350" />
      <Arrow d="M205 390V426" />
      <Arrow d="M205 466V484H70V506" />
      <Arrow d="M205 466V506" />
      <Arrow d="M205 466V484H340V506" />
      <Box x={95} y={28} w={150} lines={["New payment"]} />
      <Box x={305} y={28} w={150} lines={["The card's past"]} />
      <Box x={95} y={112} w={150} h={52} lines={["First look", "3 tree models"]} look="accent" />
      <Box x={305} y={112} w={150} h={52} lines={["Suspicion of", "earlier payments"]} />
      <Box x={95} y={196} w={176} lines={["Suspicion, remembered"]} />
      <Box x={205} y={286} w={234} h={52} lines={["Second look", "5 tree models"]} look="accent" />
      <Box x={205} y={371} w={150} lines={["Chance of fraud"]} />
      <Box x={205} y={447} w={110} lines={["Prices"]} />
      <Box x={70} y={528} w={120} lines={["Approve"]} look="approve" />
      <Box x={205} y={528} w={120} lines={["Ask a person"]} look="ask" />
      <Box x={340} y={528} w={104} lines={["Block"]} look="block" />
    </>
  );
}

function WholeSystem() {
  return (
    <>
      <rect x="4" y="4" width="392" height="290" rx="6" className={styles.group} />
      <rect x="4" y="372" width="392" height="172" rx="6" className={styles.group} />
      <Words x={18} y={24} lines={["Research, on a laptop"]} start />
      <Words x={18} y={392} lines={["Live demo"]} start />
      <Arrow d="M200 78V98" />
      <Arrow d="M200 138V158H105V176" />
      <Arrow d="M200 138V158H310V176" />
      <Arrow d="M105 218V240" />
      <Arrow d="M105 280V410" />
      <Arrow d="M310 218V410" />
      <Arrow d="M154 432H252" />
      <Arrow d="M105 494V454" />
      <Words x={113} y={312} lines={["built into", "the pages"]} start />
      <Words x={302} y={342} lines={["release, checked", "by fingerprint"]} end />
      <Words x={203} y={419} lines={["secret token"]} />
      <Box x={200} y={58} w={130} lines={["Datasets"]} />
      <Box x={200} y={119} w={130} lines={["Experiments"]} />
      <Box x={105} y={198} w={156} lines={["Experiment record"]} />
      <Box x={310} y={198} w={120} lines={["Model file"]} look="accent" />
      <Box x={105} y={261} w={184} lines={["Result pages and numbers"]} />
      <Box x={105} y={432} w={98} lines={["Website"]} />
      <Box x={310} y={432} w={114} lines={["Model service"]} look="accent" />
      <Box x={105} y={515} w={150} lines={["Visitor's browser"]} />
    </>
  );
}

function FirstPlan() {
  return (
    <>
      <Arrow d="M200 46V66" />
      <Arrow d="M200 108V126H100V146" />
      <Arrow d="M200 108V126H300V146" />
      <Arrow d="M300 188V228" />
      <Arrow d="M100 188V228" />
      <Arrow d="M155 250H238" />
      <Arrow d="M300 270V310" />
      <Box x={200} y={26} w={150} lines={["Dataset scripts"]} />
      <Box x={200} y={87} w={200} lines={["Training and evaluation"]} />
      <Box x={100} y={167} w={160} lines={["Experiment record"]} />
      <Box x={300} y={167} w={160} lines={["Checked model files"]} />
      <Box x={100} y={249} w={110} lines={["Website"]} />
      <Box x={300} y={249} w={124} lines={["Backend API"]} />
      <Box x={300} y={331} w={124} lines={["Postgres"]} />
    </>
  );
}

function OnePayment() {
  const [browser, website, service] = [62, 194, 322];
  return (
    <>
      {[browser, website, service].map((x) => (
        <path key={x} d={`M${x} 40V432`} className={styles.life} />
      ))}
      <Box x={browser} y={22} w={110} lines={["Browser"]} />
      <Box x={website} y={22} w={110} lines={["Website"]} />
      <Box x={service} y={22} w={122} lines={["Model service"]} look="accent" />
      <Words x={128} y={72} lines={["example card,", "step, changes"]} />
      <Arrow d={`M${browser} 96H${website - 2}`} />
      <Words x={258} y={124} lines={["the same,", "with the token"]} />
      <Arrow d={`M${website} 148H${service - 2}`} />
      <Box x={service} y={184} w={148} lines={["check every field"]} />
      <Box x={service} y={250} w={148} h={68} lines={["judge with", "and without", "card memory"]} />
      <Words x={258} y={312} lines={["decision,", "chance, clues"]} />
      <Arrow d={`M${service} 336H${website + 2}`} dashed />
      <Words x={128} y={370} lines={["the same,", "without the token"]} />
      <Arrow d={`M${website} 394H${browser + 2}`} dashed />
    </>
  );
}
