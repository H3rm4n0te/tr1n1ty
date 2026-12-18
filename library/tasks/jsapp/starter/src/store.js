import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { EventLog } from './log.js';
import { applyEvent, makeEvent } from './event.js';
import { StoreError } from './errors.js';
import { validateKey, validateValue } from './validate.js';

export const LOG_FILE = 'log.jsonl';

export class Store {
  #dir;
  #log;
  #state = new Map(); // key -> { version, value, deleted }
  #events = [];       // every event in the log, in seq order
  #seq = 0;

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
    for (const ev of await this.#log.readAll()) this.#apply(ev);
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

  async put(key, value) {
    validateKey(key);
    validateValue(value);
    const ev = makeEvent(this.#seq + 1, 'put', key, this.version(key) + 1, structuredClone(value));
    await this.#log.append([ev]);
    this.#apply(ev);
    return { ...ev };
  }

  async del(key) {
    validateKey(key);
    if (!this.has(key)) throw new StoreError('E_NOT_FOUND', `key not found: ${key}`);
    const ev = makeEvent(this.#seq + 1, 'del', key, this.version(key) + 1);
    await this.#log.append([ev]);
    this.#apply(ev);
    return { ...ev };
  }

  // Events of one key, oldest first.
  history(key) {
    return this.#events.filter((ev) => ev.key === key).map((ev) => structuredClone(ev));
  }

  async close() {}
}

export async function openStore(dir) {
  const store = new Store(dir);
  await store.load();
  return store;
}
