/**
 * Parse a free-text list field into a clean string array.
 * Splits on commas and newlines, trims each entry, and drops blanks.
 */
export function parseList(value: string): string[] {
  return value
    .split(/[\n,]/)
    .map((entry) => entry.trim())
    .filter((entry) => entry.length > 0);
}

/** Render a string array back into a comma-separated value for a text field. */
export function listToText(values: readonly string[]): string {
  return values.join(", ");
}
