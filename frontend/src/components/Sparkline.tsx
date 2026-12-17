const WIDTH = 64;
const HEIGHT = 26;
const PADDING = 2;

/** A tiny line showing the shape of the last hour. The exact value is next to it. */
export function Sparkline({ values }: { values: number[] }) {
  if (values.length < 2) return <svg className="sparkline" width={WIDTH} height={HEIGHT} aria-hidden />;

  const low = Math.min(...values);
  // At least one degree tall, so tiny changes do not look dramatic.
  const span = Math.max(Math.max(...values) - low, 1);
  const points = values
    .map((value, index) => {
      const x = PADDING + (index / (values.length - 1)) * (WIDTH - 2 * PADDING);
      const y = HEIGHT - PADDING - ((value - low) / span) * (HEIGHT - 2 * PADDING);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg className="sparkline" width={WIDTH} height={HEIGHT} aria-hidden>
      <polyline points={points} />
    </svg>
  );
}
