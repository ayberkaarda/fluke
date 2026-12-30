/** Lines of a file as plain text, for the list of problems. Nothing in them is ever interpreted. */
export async function linesOf(file: Blob, numbers: readonly number[]): Promise<ReadonlyMap<number, string>> {
  const found = new Map<number, string>();
  if (numbers.length === 0) return found;
  const wanted = new Set(numbers);
  const text = await file.text();
  let from = 0;
  for (let line = 1; from <= text.length && found.size < wanted.size; line++) {
    const next = text.indexOf("\n", from);
    const to = next === -1 ? text.length : next;
    if (wanted.has(line)) found.set(line, short(text.slice(from, Math.min(to, from + LONGEST + 1))));
    from = to + 1;
  }
  return found;
}

const LONGEST = 120;

function short(line: string): string {
  // Control characters and characters that turn the direction of writing could hide something.
  const plain = line.replace(/\r$/, "").replace(/[\p{Cc}\p{Cf}]/gu, "\uFFFD");
  return plain.length > LONGEST ? `${plain.slice(0, LONGEST)}\u2026` : plain;
}
