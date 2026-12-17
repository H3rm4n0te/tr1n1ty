// Events are plain objects; this module builds them and applies them to the in-memory state.
// State: Map key -> { version, value, deleted }

import { StoreError } from './errors.js';

export function makeEvent(seq, type, key, version, value) {
  // Fixed property order so log lines and CLI output are stable.
  if (type === 'put') return { seq, type, key, version, value };
  return { seq, type, key, version };
}

export function checkEvent(ev) {
  const ok = ev && Number.isInteger(ev.seq) && ev.seq > 0 && (ev.type === 'put' || ev.type === 'del') &&
    typeof ev.key === 'string' && Number.isInteger(ev.version) && ev.version > 0 &&
    (ev.type === 'del' || 'value' in ev);
  if (!ok) throw new StoreError('E_CORRUPT', `bad event: ${JSON.stringify(ev)}`);
  return ev;
}

export function applyEvent(state, ev) {
  if (ev.type === 'put') state.set(ev.key, { version: ev.version, value: ev.value, deleted: false });
  else state.set(ev.key, { version: ev.version, value: undefined, deleted: true });
}
