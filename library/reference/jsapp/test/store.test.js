import { test } from 'node:test';
import assert from 'node:assert/strict';
import { appendFileSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { openStore, StoreError } from '../src/index.js';
import { tempDir } from './helpers.js';

test('put, get and version', async () => {
  const s = await openStore(tempDir());
  assert.equal(s.version('a'), 0);
  const ev = await s.put('a', { n: 1 });
  assert.deepEqual(ev, { seq: 1, type: 'put', key: 'a', version: 1, value: { n: 1 } });
  await s.put('a', { n: 2 });
  assert.deepEqual(s.get('a'), { n: 2 });
  assert.equal(s.version('a'), 2);
  assert.equal(s.seq, 2);
  assert.equal(s.get('missing'), undefined);
});

test('del keeps the version counting', async () => {
  const s = await openStore(tempDir());
  await s.put('a', 1);
  const ev = await s.del('a');
  assert.deepEqual(ev, { seq: 2, type: 'del', key: 'a', version: 2 });
  assert.equal(s.has('a'), false);
  assert.equal((await s.put('a', 3)).version, 3);
  await assert.rejects(s.del('nope'), (e) => e instanceof StoreError && e.code === 'E_NOT_FOUND');
});

test('reopen replays the log', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 'x');
  await s.put('b', [1, 2]);
  await s.del('a');
  await s.close();
  const t = await openStore(dir);
  assert.deepEqual(t.keys(), ['b']);
  assert.equal(t.version('a'), 2);
  assert.equal(t.seq, 3);
  assert.deepEqual(t.history('a').map((e) => e.type), ['put', 'del']);
});

test('invalid keys and values are rejected', async () => {
  const s = await openStore(tempDir());
  await assert.rejects(s.put('has space', 1), { code: 'E_KEY' });
  await assert.rejects(s.put('', 1), { code: 'E_KEY' });
  await assert.rejects(s.put('k', undefined), { code: 'E_VALUE' });
  assert.equal(s.seq, 0);
});

test('a partial last line is dropped on open', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  appendFileSync(join(dir, 'log.jsonl'), '{"seq":2,"type":"put","ke');
  const t = await openStore(dir);
  assert.equal(t.seq, 1);
  await t.put('b', 2);
  const lines = readFileSync(join(dir, 'log.jsonl'), 'utf8').trim().split('\n');
  assert.equal(lines.length, 2);
  assert.equal(JSON.parse(lines[1]).key, 'b');
});
