import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as lib from '../../src/index.js';
const { openStore, ConflictError } = lib;
import { tempDir, logLines } from './_h.js';

test('concur_puts_same_key', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  const ps = [];
  for (let i = 0; i < 50; i++) ps.push(s.put('k', i));
  for (let i = 0; i < 10; i++) ps.push(s.put('o' + i, { i }));
  const evs = await Promise.all(ps);
  for (let i = 0; i < 50; i++) {
    assert.equal(evs[i].version, i + 1, `put #${i} version`);
    assert.equal(evs[i].seq, i + 1, `put #${i} seq`);
    assert.equal(evs[i].value, i);
  }
  assert.deepEqual(evs.slice(50).map((e) => e.seq), [51, 52, 53, 54, 55, 56, 57, 58, 59, 60]);
  assert.equal(s.get('k'), 49);
  const lines = logLines(dir);
  assert.equal(lines.length, 60);
  assert.deepEqual(lines.map((l) => l.seq), Array.from({ length: 60 }, (_, i) => i + 1));
  // un-awaited writes, then close: close must wait for them
  for (let i = 0; i < 20; i++) s.put('late', i);
  await s.close();
  const t = await openStore(dir);
  assert.equal(t.version('k'), 50);
  assert.equal(t.version('late'), 20);
  assert.equal(t.get('late'), 19);
  assert.equal(t.seq, 80);
});

test('concur_conflicts_and_failures', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  // 10 writers all expect a brand-new key: exactly the first one wins
  const rs = await Promise.allSettled(Array.from({ length: 10 }, (_, i) => s.put('lock', i, { expectedVersion: 0 })));
  assert.equal(rs[0].status, 'fulfilled');
  for (let i = 1; i < 10; i++) {
    assert.equal(rs[i].status, 'rejected', `writer ${i}`);
    assert.ok(ConflictError && rs[i].reason instanceof ConflictError, 'ConflictError');
    assert.equal(rs[i].reason.actualVersion, 1);
  }
  // a chain of correct expectedVersions issued without awaiting all succeed, a failing write in the middle
  // does not disturb the following ones
  const ps = [
    s.put('c', 'a', { expectedVersion: 0 }),
    s.transact([{ op: 'put', key: 'c', value: 'b', expectedVersion: 1 }, { op: 'put', key: 'd', value: 1 }]),
    s.put('c', 'bad', { expectedVersion: 1 }),
    s.del('nope'),
    s.transact([{ op: 'put', key: 'c', value: 'c', expectedVersion: 2 }, { op: 'del', key: 'd', expectedVersion: 1 }]),
    s.put('c', 'd', { expectedVersion: 3 }),
  ];
  const out = await Promise.allSettled(ps);
  assert.deepEqual(out.map((r) => r.status), ['fulfilled', 'fulfilled', 'rejected', 'rejected', 'fulfilled', 'fulfilled']);
  assert.equal(out[2].reason.code, 'E_CONFLICT');
  assert.equal(out[3].reason.code, 'E_NOT_FOUND');
  assert.equal(s.get('c'), 'd');
  assert.equal(s.has('d'), false);
  assert.equal(s.seq, 7);
  await s.close();
  const lines = logLines(dir);
  assert.deepEqual(lines.map((l) => l.seq), [1, 2, 3, 4, 5, 6, 7]);
});

test('concur_with_compact', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  for (let i = 0; i < 10; i++) await s.put('pre' + i, i);
  const ps = [];
  for (let i = 0; i < 15; i++) ps.push(s.put('n', i));
  const c = s.compact();
  for (let i = 15; i < 30; i++) ps.push(s.put('n', i));
  const c2 = s.compact();
  ps.push(s.put('after', true));
  const res = await c;
  await Promise.all(ps);
  assert.deepEqual(res, { folded: 25, seq: 25 });
  assert.deepEqual(await c2, { folded: 15, seq: 40 });
  assert.deepEqual(s.stats(), { keys: 12, seq: 41, logEvents: 1, snapshotSeq: 40 });
  await s.close();
  const t = await openStore(dir);
  assert.equal(t.version('n'), 30);
  assert.equal(t.get('n'), 29);
  assert.equal(t.get('after'), true);
  assert.equal(t.seq, 41);
  assert.deepEqual(t.stats(), { keys: 12, seq: 41, logEvents: 1, snapshotSeq: 40 });
});
