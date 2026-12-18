// Snapshot file: {"seq": n, "entries": {key: {version, value} | {version, deleted: true}}}
import { open, readFile, rename } from 'node:fs/promises';
import { StoreError } from './errors.js';

export async function writeAtomic(path, text) {
  const tmp = path + '.tmp';
  const fh = await open(tmp, 'w');
  try {
    await fh.writeFile(text, 'utf8');
    await fh.sync();
  } finally {
    await fh.close();
  }
  await rename(tmp, path);
}

export async function readSnapshot(path) {
  let text;
  try {
    text = await readFile(path, 'utf8');
  } catch (err) {
    if (err.code === 'ENOENT') return null;
    throw err;
  }
  let snap;
  try {
    snap = JSON.parse(text);
  } catch {
    throw new StoreError('E_CORRUPT', `${path} is not JSON`);
  }
  if (!snap || !Number.isInteger(snap.seq) || typeof snap.entries !== 'object') {
    throw new StoreError('E_CORRUPT', `${path} is not a snapshot`);
  }
  return snap;
}

export function snapshotFromState(seq, state) {
  const entries = {};
  for (const [key, e] of state) {
    entries[key] = e.deleted ? { version: e.version, deleted: true } : { version: e.version, value: e.value };
  }
  return { seq, entries };
}

export function stateFromSnapshot(snap) {
  const state = new Map();
  for (const [key, e] of Object.entries(snap.entries)) {
    state.set(key, { version: e.version, value: e.deleted ? undefined : e.value, deleted: Boolean(e.deleted) });
  }
  return state;
}

export async function writeSnapshot(path, seq, state) {
  await writeAtomic(path, JSON.stringify(snapshotFromState(seq, state)) + '\n');
}
