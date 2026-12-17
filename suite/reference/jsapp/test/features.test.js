import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { openStore, StoreError, ConflictError } from '../src/index.js';
import { cli, tempDir } from './helpers.js';

test('expectedVersion conflict', async () => {
  const s = await openStore(tempDir());
  await s.put('a', 1, { expectedVersion: 0 });
  await assert.rejects(s.put('a', 2, { expectedVersion: 0 }), (e) =>
    e instanceof ConflictError && e instanceof StoreError && e.code === 'E_CONFLICT' && e.actualVersion === 1);
  assert.equal(s.seq, 1);
});

test('transaction is all or nothing', async () => {
  const s = await openStore(tempDir());
  await s.put('a', 1);
  await assert.rejects(s.transact([{ op: 'put', key: 'b', value: 1 }, { op: 'put', key: 'a', value: 2, expectedVersion: 5 }]),
    { code: 'E_CONFLICT' });
  assert.equal(s.has('b'), false);
  const evs = await s.transact([{ op: 'put', key: 'b', value: 1 }, { op: 'del', key: 'a', expectedVersion: 1 }]);
  assert.deepEqual(evs.map((e) => e.seq), [2, 3]);
});

test('compact then reopen keeps state and seq', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  await s.put('b', 2);
  await s.del('b');
  assert.deepEqual(await s.compact(), { folded: 3, seq: 3 });
  assert.equal(readdirSync(dir).some((f) => f.endsWith('.tmp')), false);
  await s.close();
  const t = await openStore(dir);
  assert.deepEqual(t.stats(), { keys: 1, seq: 3, logEvents: 0, snapshotSeq: 3 });
  assert.equal((await t.put('b', 3)).version, 3);
  assert.ok(existsSync(join(dir, 'snapshot.json')));
});

test('events iterator filters and is fixed at start', async () => {
  const s = await openStore(tempDir());
  for (let i = 0; i < 5; i++) await s.put('k' + i, i);
  await s.del('k0');
  const seen = [];
  for await (const ev of s.events({ from: 2, type: 'put' })) {
    seen.push(ev.seq);
    if (seen.length === 1) await s.put('late', 1);
  }
  assert.deepEqual(seen, [2, 3, 4, 5]);
});

test('concurrent puts are serialised', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  const evs = await Promise.all(Array.from({ length: 30 }, (_, i) => s.put('k', i)));
  assert.deepEqual(evs.map((e) => e.version), Array.from({ length: 30 }, (_, i) => i + 1));
  await s.close();
  assert.equal((await openStore(dir)).version('k'), 30);
});

test('cli conflict exit code and stats', () => {
  const dir = tempDir();
  cli(dir, 'put', 'a', '1');
  assert.deepEqual(cli(dir, 'put', 'a', '2', '--expect', '0'),
    { code: 3, out: '', err: 'error: conflict on a: expected version 0, actual 1\n' });
  assert.equal(cli(dir, 'compact').out, 'compacted 1 events, snapshot at seq 1\n');
  assert.equal(cli(dir, 'stats').out, 'keys: 1\nseq: 1\nlog events: 0\nsnapshot seq: 1\n');
});
