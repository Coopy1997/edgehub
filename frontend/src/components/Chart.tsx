import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { Range } from "../api";
import { formatAxis, formatMoment } from "../format";

export interface Point {
  time: number;
  value: number;
}

interface Props {
  label: string;
  points: Point[];
  start: number;
  end: number;
  range: Range;
  bucketMs: number;
  height: number;
  /** The smallest span of the y axis, so sensor noise does not look like drama. */
  minSpan: number;
  isLive: boolean;
  activeIndex: number | null;
  onActiveChange: (index: number | null) => void;
}

const AXIS_WIDTH = 40;
const AXIS_HEIGHT = 26;
const TOP = 10;
const MINUTE = 60_000;
const X_STEPS: Record<Range, number> = {
  "15m": 5 * MINUTE,
  "1h": 15 * MINUTE,
  "24h": 6 * 60 * MINUTE,
  "7d": 24 * 60 * MINUTE,
};

/** Rounds a step up to 1, 2 or 5 times a power of ten, so labels are clean numbers. */
function niceStep(rough: number): number {
  const power = 10 ** Math.floor(Math.log10(rough));
  return ([1, 2, 5].find((factor) => factor * power >= rough) ?? 10) * power;
}

function yScale(points: Point[], minSpan: number) {
  let low = Math.min(...points.map((point) => point.value));
  let high = Math.max(...points.map((point) => point.value));
  const padding = Math.max(minSpan - (high - low), (high - low) * 0.2) / 2;
  low -= padding;
  high += padding;
  const step = niceStep((high - low) / 3);
  const ticks: number[] = [];
  for (let tick = Math.ceil(low / step) * step; tick <= high; tick += step) ticks.push(tick);
  return { low, high, ticks, decimals: step < 1 ? 1 : 0 };
}

function xTicks(start: number, end: number, range: Range): number[] {
  const step = X_STEPS[range];
  // Line ticks up with local time, so days begin at the reader's midnight.
  const offset = new Date(end).getTimezoneOffset() * MINUTE;
  const ticks: number[] = [];
  for (let tick = Math.ceil((start - offset) / step) * step + offset; tick <= end; tick += step) {
    ticks.push(tick);
  }
  return ticks;
}

/** Splits the points wherever the device was silent, so the line shows a real gap. */
function splitAtGaps(points: Point[], bucketMs: number): Point[][] {
  const longestGap = Math.max(bucketMs * 2.5, 90_000);
  const segments: Point[][] = [];
  points.forEach((point, index) => {
    const previous = points[index - 1];
    if (!previous || point.time - previous.time > longestGap) segments.push([]);
    segments.at(-1)!.push(point);
  });
  return segments;
}

export function Chart(props: Props) {
  const { label, points, start, end, range, bucketMs, height, minSpan, isLive } = props;
  const { activeIndex, onActiveChange } = props;
  const container = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const gradientId = useId();

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(container.current!);
    return () => observer.disconnect();
  }, []);

  const plotWidth = Math.max(width - AXIS_WIDTH, 0);
  const bottom = height - AXIS_HEIGHT;
  const { low, high, ticks, decimals } = yScale(points, minSpan);
  // The newest bucket can start slightly outside the window, so keep it inside.
  const x = (time: number) =>
    Math.min(Math.max(((time - start) / (end - start)) * plotWidth, 0), plotWidth);
  const y = (value: number) => bottom - ((value - low) / (high - low)) * (bottom - TOP);

  const toPath = (segment: Point[]) =>
    segment
      .map((point, index) => {
        return `${index ? "L" : "M"}${x(point.time).toFixed(1)},${y(point.value).toFixed(1)}`;
      })
      .join("");
  const segments = splitAtGaps(points, bucketMs);
  const last = points.at(-1)!;
  const active = activeIndex === null ? undefined : points[activeIndex];

  function handlePointer(event: PointerEvent<SVGSVGElement>) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const time = start + ((event.clientX - left) / plotWidth) * (end - start);
    let nearest = 0;
    points.forEach((point, index) => {
      if (Math.abs(point.time - time) < Math.abs(points[nearest]!.time - time)) nearest = index;
    });
    onActiveChange(nearest);
  }

  function handleKey(event: KeyboardEvent) {
    const from = activeIndex ?? points.length - 1;
    const moves: Record<string, number | null> = {
      ArrowLeft: Math.max(from - 1, 0),
      ArrowRight: Math.min(from + 1, points.length - 1),
      Home: 0,
      End: points.length - 1,
      Escape: null,
    };
    if (!(event.key in moves)) return;
    event.preventDefault();
    onActiveChange(moves[event.key]!);
  }

  return (
    <div className="chart" ref={container} style={{ height }}>
      {plotWidth > 0 && (
        <svg
          width={width}
          height={height}
          tabIndex={0}
          role="img"
          aria-label={`${label} chart. Use the left and right arrow keys to read values.`}
          onPointerDown={handlePointer}
          onPointerMove={handlePointer}
          onPointerLeave={() => onActiveChange(null)}
          onKeyDown={handleKey}
          onBlur={() => onActiveChange(null)}
        >
          <defs>
            <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="var(--series)" stopOpacity="0.16" />
              <stop offset="1" stopColor="var(--series)" stopOpacity="0" />
            </linearGradient>
          </defs>

          {ticks.map((tick) => (
            <g key={tick}>
              <line className="grid" x1={0} x2={plotWidth} y1={y(tick)} y2={y(tick)} />
              <text className="axis" x={width} y={y(tick)} dy="0.35em" textAnchor="end">
                {tick.toFixed(decimals)}
              </text>
            </g>
          ))}
          {xTicks(start, end, range)
            .filter((tick) => x(tick) > 18 && x(tick) < plotWidth - 18)
            .map((tick) => (
              <text key={tick} className="axis" x={x(tick)} y={height - 5} textAnchor="middle">
                {formatAxis(tick, range)}
              </text>
            ))}

          <g className="reveal">
            {segments.map((segment) => {
              const path = toPath(segment);
              const first = x(segment[0]!.time);
              const final = x(segment.at(-1)!.time);
              return (
                <g key={segment[0]!.time}>
                  <path
                    d={`${path}L${final},${bottom}L${first},${bottom}Z`}
                    fill={`url(#${gradientId})`}
                  />
                  <path className="line" d={path} />
                </g>
              );
            })}
          </g>

          {active ? (
            <g>
              <line
                className="crosshair"
                x1={x(active.time)}
                x2={x(active.time)}
                y1={TOP}
                y2={bottom}
              />
              <circle className="dot" cx={x(active.time)} cy={y(active.value)} r={5} />
            </g>
          ) : (
            <g>
              {isLive && <circle className="pulse" cx={x(last.time)} cy={y(last.value)} r={5} />}
              <circle className="dot" cx={x(last.time)} cy={y(last.value)} r={5} />
            </g>
          )}
        </svg>
      )}
      {/* Announces the value to screen readers while moving with the arrow keys. */}
      <span className="visually-hidden" aria-live="polite">
        {active && `${active.value.toFixed(1)} at ${formatMoment(active.time, range)}`}
      </span>
    </div>
  );
}
