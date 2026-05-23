const HINT_PATTERN = /^\s*\/\/\s*HINT:\s*(.+)/;

export function extractHints(content: string): string[] {
  const hints: string[] = [];
  for (const line of content.split("\n")) {
    const match = HINT_PATTERN.exec(line);
    if (match) {
      hints.push(match[1].trim());
    }
  }
  return hints;
}
