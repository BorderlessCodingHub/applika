/**
 * The preview of a new interview type's or report stage type's key
 * (ADR-0029): its English name lower-cased, every Unicode mark dropped
 * after NFD (`\p{M}`), every run of other characters one `_`, at most 40
 * characters. The key stored is the one the API makes (`type_key` in the
 * backend), which drops only the marks with a combining class
 * (`unicodedata.combining`): the two agree on accents and on every mark
 * with a combining class, but a mark of class 0 (an enclosing one such as
 * U+20DD) is dropped here and becomes `_` there. The sheet only previews
 * the key; the list shows the stored one once it is created.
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
