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

export function formatHistoryLine(ev) {
  return ev.type === 'put' ? `${ev.seq} put v${ev.version} ${JSON.stringify(ev.value)}` : `${ev.seq} del v${ev.version}`;
}

export function formatCompact({ folded, seq }) {
  return `compacted ${folded} events, snapshot at seq ${seq}`;
}

export function formatStats(s) {
  return `keys: ${s.keys}\nseq: ${s.seq}\nlog events: ${s.logEvents}\nsnapshot seq: ${s.snapshotSeq}`;
}
