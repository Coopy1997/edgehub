import type { History, Range } from "../api";
import { formatMoment, formatValue } from "../format";
import { Chart } from "./Chart";

interface Props {
  metric: "temperature" | "humidity";
  label: string;
  unit: string;
  current: number;
  history: History | undefined;
  range: Range;
  minSpan: number;
  height: number;
  isLive: boolean;
  activeIndex: number | null;
  onActiveChange: (index: number | null) => void;
}

/** One measurement: a large number, its range, and the chart it came from. */
export function Metric(props: Props) {
  const { metric, label, unit, current, history, range, height, activeIndex } = props;
  const points =
    history?.points.map((point) => ({ time: Date.parse(point.time), value: point[metric] })) ?? [];
  const active = activeIndex === null ? undefined : points[activeIndex];
  const summary = history?.[metric];

  return (
    <section className="metric" data-metric={metric}>
      <header>
        <div>
          <h2>{label}</h2>
          {/* While you point at the chart, the big number shows that moment. */}
          <p className="figure">
            {formatValue(active?.value ?? current)}
            <span>{unit}</span>
          </p>
          <p className="secondary">
            {active ? formatMoment(active.time, range) : props.isLive ? "Now" : "Last reading"}
          </p>
        </div>
        {summary && (
          <dl className="summary">
            <div>
              <dt>Low</dt>
              <dd>{formatValue(summary.min)}</dd>
            </div>
            <div>
              <dt>Average</dt>
              <dd>{formatValue(summary.avg)}</dd>
            </div>
            <div>
              <dt>High</dt>
              <dd>{formatValue(summary.max)}</dd>
            </div>
          </dl>
        )}
      </header>

      {history && points.length > 0 ? (
        <Chart
          // A new key restarts the line's drawing animation when the range changes.
          key={range}
          label={label}
          points={points}
          start={Date.parse(history.start)}
          end={Date.parse(history.end)}
          range={range}
          bucketMs={history.bucket_seconds * 1000}
          height={height}
          minSpan={props.minSpan}
          isLive={props.isLive}
          activeIndex={activeIndex}
          onActiveChange={props.onActiveChange}
        />
      ) : (
        <div className="chart-empty" style={{ height }}>
          {history && "No readings in this period. Try a longer range."}
        </div>
      )}
    </section>
  );
}
