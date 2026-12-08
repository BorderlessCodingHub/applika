/**
 * The key of a new interview type or report stage type (ADR-0029): its
 * English name lower-cased, accents dropped (every combining mark after
 * NFD, as the backend's `unicodedata.combining`), every run of other
 * characters one `_`, at most 40 characters. The API makes the same key
 * (`type_key` in the backend); the sheet only previews it.
 */
export const MAX_TYPE_KEY = 40;

export function typeKeyOf(nameEn: string): string {
  return nameEn
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, MAX_TYPE_KEY)
    .replace(/_+$/g, "");
}

/** Move `keys[index]` by `delta` places; the same array when it cannot move. */
export function moveKey(
  keys: readonly string[],
  index: number,
  delta: number,
): string[] {
  const target = index + delta;
  if (index < 0 || target < 0 || target >= keys.length) return [...keys];
  const next = [...keys];
  const [moved] = next.splice(index, 1);
  next.splice(target, 0, moved);
  return next;
}
