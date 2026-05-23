import { describe, it, expect } from "vitest";
import { extractHints } from "../lib/hints";

describe("extractHints", () => {
  it("extracts single HINT comment", () => {
    const content = `import { test } from '@playwright/test';
// HINT: use data-testid for submit button
test('checkout', async ({ page }) => {});`;
    expect(extractHints(content)).toEqual(["use data-testid for submit button"]);
  });

  it("extracts multiple HINT comments", () => {
    const content = `// HINT: wait for network idle
const x = 1;
// HINT: login first`;
    expect(extractHints(content)).toEqual([
      "wait for network idle",
      "login first",
    ]);
  });

  it("returns empty array when no hints", () => {
    expect(extractHints("const x = 1;\n// regular comment")).toEqual([]);
  });

  it("handles HINT with extra whitespace", () => {
    expect(extractHints("//   HINT:   trim me  ")).toEqual(["trim me"]);
  });

  it("is case-sensitive — lowercase hint is ignored", () => {
    expect(extractHints("// hint: not a hint")).toEqual([]);
  });

  it("handles empty content", () => {
    expect(extractHints("")).toEqual([]);
  });

  it("extracts hints from lines starting with HINT pattern", () => {
    const content = `const s = "// HINT: inside string";
// HINT: real hint`;
    const hints = extractHints(content);
    expect(hints).toContain("real hint");
  });
});
