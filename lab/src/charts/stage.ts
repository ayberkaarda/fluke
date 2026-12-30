/** Colours of the marks. They are the same as in styles/tokens.css. */
export const INK = "#2e0f38";
export const MARK = "#b0005a";
export const SUN = "#ffcb2e";
export const DAWN = "#ffdf7e";

export interface Tag {
  readonly x: number;
  readonly y: number;
  readonly text: string;
  /** Which part of the word stands at x: 0 its left end, 0.5 the middle, 1 the right end. */
  readonly anchor?: number;
  readonly look?: string;
}

/** What a chart draws on: canvases in CSS pixels, and words as HTML above them. */
export interface Stage {
  readonly w: number;
  readonly h: number;
  readonly layers: readonly CanvasRenderingContext2D[];
  readonly x: CanvasRenderingContext2D;
  readonly words: (tags: readonly (Tag | false)[]) => void;
}

/** Null while the chart has no size, or in a browser without canvas. */
export function stageOf(box: HTMLElement): Stage | null {
  const w = box.clientWidth;
  const h = box.clientHeight;
  if (w === 0 || h === 0) return null;
  // More than 2 device pixels for each CSS pixel cannot be seen and cost time.
  const scale = Math.min(2, Math.max(1, devicePixelRatio));
  const layers: CanvasRenderingContext2D[] = [];
  for (const canvas of box.querySelectorAll("canvas")) {
    const width = Math.round(w * scale);
    const height = Math.round(h * scale);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const context = canvas.getContext("2d");
    if (context === null) return null;
    context.setTransform(scale, 0, 0, scale, 0, 0);
    layers.push(context);
  }
  const x = layers[0];
  const holder = box.querySelector<HTMLElement>(".tags");
  if (x === undefined || holder === null) return null;
  return {
    w,
    h,
    layers,
    x,
    words: (tags) => {
      write(holder, w, tags.filter((tag) => tag !== false));
    },
  };
}

/** Words are pushed back into the frame if they would stand outside of it. */
function write(holder: HTMLElement, w: number, tags: readonly Tag[]): void {
  while (holder.childElementCount > tags.length) holder.lastElementChild?.remove();
  while (holder.childElementCount < tags.length) holder.append(document.createElement("span"));
  const spans = [...holder.children] as HTMLElement[];
  tags.forEach((tag, i) => {
    const span = spans[i];
    if (span === undefined) return;
    const look = `tag ${tag.look ?? ""}`;
    if (span.className !== look) span.className = look;
    if (span.textContent !== tag.text) span.textContent = tag.text;
  });
  // All widths are read before anything moves, so the browser lays out once.
  const widths = spans.map((span) => span.offsetWidth);
  tags.forEach((tag, i) => {
    const span = spans[i];
    const width = widths[i] ?? 0;
    if (span === undefined) return;
    const left = Math.max(0, Math.min(w - width, tag.x - width * (tag.anchor ?? 0)));
    span.style.transform = `translate(${String(Math.round(left))}px, ${String(Math.round(tag.y))}px)`;
  });
}

export function line(
  x: CanvasRenderingContext2D,
  count: number,
  X: (i: number) => number,
  Y: (i: number) => number,
  colour: string,
  width: number,
  dash: readonly number[] = [],
): void {
  x.strokeStyle = colour;
  x.lineWidth = width;
  x.lineJoin = "round";
  x.setLineDash([...dash]);
  x.beginPath();
  for (let i = 0; i < count; i++) x.lineTo(X(i), Y(i));
  x.stroke();
  x.setLineDash([]);
}

export function ball(x: CanvasRenderingContext2D, a: number, b: number, r = 12): void {
  for (const [colour, radius] of [
    ["#fff", r + 4],
    [MARK, r],
  ] as const) {
    x.fillStyle = colour;
    x.beginPath();
    x.arc(a, b, radius, 0, 7);
    x.fill();
  }
}
