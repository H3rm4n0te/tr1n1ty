// Text formats used by the CLI.

export function formatPut(ev) {
  return `${ev.key} v${ev.version} seq ${ev.seq}`;
}

export function formatDel(ev) {
  return `${ev.key} deleted v${ev.version} seq ${ev.seq}`;
}

export function formatValue(value) {
  return JSON.stringify(value);
}

// CLI values: valid JSON is parsed, anything else is taken as a plain string.
export function parseValue(text) {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}
