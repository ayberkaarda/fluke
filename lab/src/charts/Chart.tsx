import { useLayoutEffect, useRef } from "react";
import { type Stage, stageOf } from "./stage.ts";

interface Props {
  /** Draws everything. `part` goes from 0 to 1 while a change runs, and `begins` marks its start. */
  readonly draw: (stage: Stage, part: number, begins: boolean) => void;
  readonly label: string;
  readonly className?: string;
  readonly layers?: 1 | 2;
  /** A change runs each time this value is another one. */
  readonly change?: unknown;
  /** Milliseconds of a change. 0 shows the new state at once, as with reduced motion. */
  readonly time?: number;
  /** What stands here belongs to settings of before. */
  readonly busy?: boolean;
}

export function Chart({ draw, label, className = "", layers = 1, change, time = 0, busy = false }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const latest = useRef(draw);
  const part = useRef(1);

  useLayoutEffect(() => {
    latest.current = draw;
  });

  // A new state starts from what is visible, and it may interrupt a change that still runs.
  useLayoutEffect(() => {
    const element = box.current;
    if (element === null) return;
    const paint = (begins: boolean) => {
      const stage = stageOf(element);
      if (stage !== null) latest.current(stage, part.current, begins);
    };
    if (time === 0) {
      part.current = 1;
      paint(true);
      return;
    }
    let frame = 0;
    const began = performance.now();
    part.current = 0;
    paint(true);
    const step = (now: number) => {
      const share = Math.max(0, Math.min(1, (now - began) / time));
      part.current = 1 - (1 - share) ** 3;
      paint(false);
      if (share < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [change, time]);

  useLayoutEffect(() => {
    const element = box.current;
    const stage = element === null ? null : stageOf(element);
    if (stage !== null) latest.current(stage, part.current, false);
  }, [draw]);

  useLayoutEffect(() => {
    const element = box.current;
    if (element === null || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      const stage = stageOf(element);
      if (stage !== null) latest.current(stage, part.current, false);
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, []);

  return (
    <div className={`chart ${className}`} role="img" aria-label={label} aria-busy={busy} ref={box}>
      <canvas aria-hidden="true" />
      {layers === 2 && <canvas aria-hidden="true" />}
      <div className="tags" aria-hidden="true" />
    </div>
  );
}
