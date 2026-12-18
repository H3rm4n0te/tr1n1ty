import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { EventLog } from './log.js';
import { applyEvent, makeEvent } from './event.js';
import { ConflictError, StoreError } from './errors.js';
import { validateKey, validateValue } from './validate.js';
import { WriteQueue } from './queue.js';
import { readSnapshot, stateFromSnapshot, writeSnapshot } from './snapshot.js';

export const LOG_FILE = 'log.jsonl';
export const SNAPSHOT_FILE = 'snapshot.json';

function checkPositiveInt(name, v) {
  if (v !== undefined && !(Number.isInteger(v) && v >= 1)) {
    throw new StoreError('E_ARG', `${name} must be an integer >= 1`);
  }
}

export class Store {
  #dir;
  #log;
  #queue = new WriteQueue();
  #state = new Map(); // key -> { version, value, deleted }
  #events = [];       // events in the log after the snapshot, in seq order
  #seq = 0;
  #snapshotSeq = 0;

  constructor(dir) {
    this.#dir = dir;
    this.#log = new EventLog(join(dir, LOG_FILE));
  }

  get dir() {
    return this.#dir;
  }

  // Last sequence number written (0 for an empty store).
  get seq() {
    return this.#seq;
  }

  async load() {
    await mkdir(this.#dir, { recursive: true });
    const snap = await readSnapshot(join(this.#dir, SNAPSHOT_FILE));
    if (snap) {
      this.#state = stateFromSnapshot(snap);
      this.#seq = this.#snapshotSeq = snap.seq;
    }
    for (const ev of await this.#log.readAll()) {
      if (ev.seq > this.#snapshotSeq) this.#apply(ev);
    }
  }

  #apply(ev) {
    applyEvent(this.#state, ev);
    this.#events.push(ev);
    this.#seq = ev.seq;
  }

  get(key) {
    const e = this.#state.get(key);
    return e && !e.deleted ? structuredClone(e.value) : undefined;
  }

  has(key) {
    const e = this.#state.get(key);
    return Boolean(e && !e.deleted);
  }

  // Number of events ever written for the key (put or del); 0 if never written.
  version(key) {
    return this.#state.get(key)?.version ?? 0;
  }

  // Live (not deleted) keys, sorted.
  keys() {
    return [...this.#state].filter(([, e]) => !e.deleted).map(([k]) => k).sort();
  }

  async put(key, value, { expectedVersion } = {}) {
    const [ev] = await this.transact([{ op: 'put', key, value, expectedVersion }]);
    return ev;
  }

  async del(key, { expectedVersion } = {}) {
    const [ev] = await this.transact([{ op: 'del', key, expectedVersion }]);
    return ev;
  }

  transact(ops) {
    if (!Array.isArray(ops)) return Promise.reject(new StoreError('E_ARG', 'ops must be an array'));
    ops = ops.map((o) => ({ ...o, value: o && 'value' in o ? structuredClone(o.value) : undefined }));
    return this.#queue.run(() => this.#transactNow(ops));
  }

  async #transactNow(ops) {
    const seen = new Set();
    for (const o of ops) {
      if (o.op !== 'put' && o.op !== 'del') throw new StoreError('E_ARG', `unknown op: ${o.op}`);
      validateKey(o.key);
      if (seen.has(o.key)) throw new StoreError('E_ARG', `key appears twice in transaction: ${o.key}`);
      seen.add(o.key);
      if (o.op === 'put') validateValue(o.value);
      if (o.expectedVersion !== undefined && o.expectedVersion !== this.version(o.key)) {
        throw new ConflictError(o.key, o.expectedVersion, this.version(o.key));
      }
      if (o.op === 'del' && !this.has(o.key)) throw new StoreError('E_NOT_FOUND', `key not found: ${o.key}`);
    }
    if (ops.length === 0) return [];
    const events = ops.map((o, i) =>
      makeEvent(this.#seq + 1 + i, o.op, o.key, this.version(o.key) + 1, o.op === 'put' ? o.value : undefined));
    await this.#log.append(events);
    for (const ev of events) this.#apply(ev);
    return events.map((ev) => structuredClone(ev));
  }

  compact() {
    return this.#queue.run(async () => {
      const folded = this.#events.length;
      const seq = this.#seq;
      await writeSnapshot(join(this.#dir, SNAPSHOT_FILE), seq, this.#state);
      await this.#log.replace([]);
      this.#events = [];
      this.#snapshotSeq = seq;
      return { folded, seq };
    });
  }

  stats() {
    return { keys: this.keys().length, seq: this.#seq, logEvents: this.#events.length, snapshotSeq: this.#snapshotSeq };
  }

  // Events of one key in the log, oldest first.
  history(key) {
    return this.#events.filter((ev) => ev.key === key).map((ev) => structuredClone(ev));
  }

  events({ from, to, type } = {}) {
    checkPositiveInt('from', from);
    checkPositiveInt('to', to);
    if (type !== undefined && type !== 'put' && type !== 'del') throw new StoreError('E_ARG', `bad type: ${type}`);
    const store = this;
    return {
      async *[Symbol.asyncIterator]() {
        const list = store.#events.slice(); // fixed when iteration starts
        for (const ev of list) {
          if (from !== undefined && ev.seq < from) continue;
          if (to !== undefined && ev.seq > to) break;
          if (type !== undefined && ev.type !== type) continue;
          yield structuredClone(ev);
        }
      },
    };
  }

  async close() {
    await this.#queue.idle();
  }
}

export async function openStore(dir) {
  const store = new Store(dir);
  await store.load();
  return store;
}
