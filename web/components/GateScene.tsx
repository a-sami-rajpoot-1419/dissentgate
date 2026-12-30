import styles from "./GateScene.module.css";

const past = Array.from({ length: 11 }, (_, i) => 24 + i * 22);

/** Three payments reach the gate: one passes, one goes to a person, one stops. */
export function GateScene() {
  return (
    <svg className={styles.scene} viewBox="0 0 600 400" fill="none" role="img" aria-labelledby="scene-title">
      <title id="scene-title">
        Payments travel to a gate. One passes, one is sent to a person and one is stopped. The gate looks at the
        card&rsquo;s earlier payments each time.
      </title>
      <g className={styles.lanes}>
        <path d="M0 190H300" />
        <path d="M300 190H600" />
        <path d="M300 190c60 0 60-110 120-110h180" />
      </g>
      <g className={styles.memory}>
        <path d="M24 318H262c26 0 38-14 38-40v-60" />
        {past.map((x, i) => (
          <circle key={x} cx={x} cy="318" r={i % 4 === 1 ? 6 : 4} />
        ))}
      </g>
      <path className={styles.posts} d="M300 96v122M396 160v58" />
      <path className={styles.bar} d="M300 160h92" />
      <circle className={`${styles.payment} ${styles.passes}`} r="9" />
      <circle className={`${styles.payment} ${styles.asked}`} r="9" />
      <circle className={`${styles.payment} ${styles.stopped}`} r="9" />
      <g className={styles.words}>
        <text x="600" y="222" textAnchor="end" className={styles.approve}>
          Approve
        </text>
        <text x="600" y="62" textAnchor="end" className={styles.ask}>
          Ask a person
        </text>
        <text x="284" y="166" textAnchor="end" className={styles.block}>
          Block
        </text>
        <text x="24" y="354">
          What the card did before
        </text>
      </g>
    </svg>
  );
}
