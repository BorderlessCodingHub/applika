import { describe, expect, it } from "vitest";

import {
  MAX_TYPE_KEY,
  moveKey,
  typeKeyOf,
} from "@/components/admin/interview-types/type-key";

/**
 * The key a new interview type or report stage type gets (ADR-0029, R-024):
 * the sheet previews what the API makes (`type_key` in
 * `backend/app/application/use_cases/interview_types/rules.py`); the API's
 * key is the one stored.
 */
describe("typeKeyOf", () => {
  it("lower-cases, drops accents and joins the rest with one _", () => {
    expect(typeKeyOf("  Café  com Código! ")).toBe("cafe_com_codigo");
    expect(typeKeyOf("Pair-Programming")).toBe("pair_programming");
    expect(typeKeyOf("!!!")).toBe("");
  });

  it("drops every combining mark, as the backend's unicodedata.combining", () => {
    // U+1AB0 and U+20D7 sit outside U+0300–U+036F; both have a combining
    // class, so the backend drops them and keeps the word whole.
    expect(typeKeyOf("Ca᪰fe")).toBe("cafe");
    expect(typeKeyOf("Ve⃗ctor round")).toBe("vector_round");
  });

  it("also drops a mark of combining class 0, which the backend makes _", () => {
    // U+20DD (combining enclosing circle) is a mark with class 0: the
    // preview drops it ("ab"); the API stores "a_b". The preview is only a
    // preview: the list shows the stored key.
    expect(typeKeyOf("a\u20DDb")).toBe("ab");
  });

  it("stops at 40 characters, never on a trailing _", () => {
    const key = typeKeyOf(`${"a".repeat(39)} b`);
    expect(key).toBe("a".repeat(39));
    expect(typeKeyOf("x".repeat(60))).toHaveLength(MAX_TYPE_KEY);
  });
});

describe("moveKey", () => {
  it("moves a key one place and leaves the ends where they are", () => {
    expect(moveKey(["a", "b", "c"], 0, 1)).toEqual(["b", "a", "c"]);
    expect(moveKey(["a", "b", "c"], 0, -1)).toEqual(["a", "b", "c"]);
    expect(moveKey(["a", "b", "c"], 2, 1)).toEqual(["a", "b", "c"]);
  });
});
