import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import * as lib from '../../src/index.js';
import { tempDir, logLines } from './_h.js';
const { openStore, StoreError, ConflictError } = lib;

test('txn_expected_version', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  assert.equal((await s.put('a', 1, { expectedVersion: 0 })).version, 1);
  assert.equal((await s.put('a', 2, { expectedVersion: 1 })).version, 2);
  await assert.rejects(s.put('a', 3, { expectedVersion: 1 }), (e) => e.code === 'E_CONFLICT');
  await assert.rejects(s.put('b', 3, { expectedVersion: 2 }), (e) => e.code === 'E_CONFLICT');
  assert.equal((await s.del('a', { expectedVersion: 2 })).version, 3);
  await s.put('a', 'x');
  await assert.rejects(s.del('a', { expectedVersion: 3 }), (e) => e.code === 'E_CONFLICT');
  assert.equal((await s.put('a', 'y', {})).version, 5);
  assert.equal((await s.put('a', 'z', { expectedVersion: undefined })).version, 6);
  assert.equal(s.seq, 6);
  assert.deepEqual(s.get('a'), 'z');
  assert.equal(logLines(dir).length, 6);
});

test('txn_conflict_error_shape', async () => {
  assert.equal(typeof ConflictError, 'function', 'ConflictError not exported from src/index.js');
  const s = await openStore(tempDir());
  await s.put('acct:1', 10);
  await s.put('acct:1', 20);
  let err;
  try { await s.put('acct:1', 30, { expectedVersion: 1 }); } catch (e) { err = e; }
  assert.ok(err instanceof ConflictError);
  assert.ok(err instanceof StoreError);
  assert.ok(err instanceof Error);
  assert.equal(err.name, 'ConflictError');
  assert.equal(err.code, 'E_CONFLICT');
  assert.equal(err.key, 'acct:1');
  assert.equal(err.expectedVersion, 1);
  assert.equal(err.actualVersion, 2);
  assert.equal(err.message, 'conflict on acct:1: expected version 1, actual 2');
  assert.deepEqual(s.get('acct:1'), 20);
});

test('txn_atomic', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  await s.put('b', 2);
  const before = readFileSync(join(dir, 'log.jsonl'), 'utf8');
  let err;
  try {
    await s.transact([
      { op: 'put', key: 'c', value: 3 },
      { op: 'put', key: 'a', value: 9, expectedVersion: 7 },
      { op: 'put', key: 'b', value: 9, expectedVersion: 8 },
    ]);
  } catch (e) { err = e; }
  assert.ok(err instanceof ConflictError, 'expected ConflictError');
  assert.equal(err.key, 'a');
  assert.equal(readFileSync(join(dir, 'log.jsonl'), 'utf8'), before);
  assert.equal(s.seq, 2);
  assert.equal(s.has('c'), false);
  assert.deepEqual(s.get('a'), 1);
  const evs = await s.transact([
    { op: 'put', key: 'c', value: { n: 3 } },
    { op: 'del', key: 'a', expectedVersion: 1 },
    { op: 'put', key: 'b', value: 22, expectedVersion: 1 },
  ]);
  assert.deepEqual(evs, [
    { seq: 3, type: 'put', key: 'c', version: 1, value: { n: 3 } },
    { seq: 4, type: 'del', key: 'a', version: 2 },
    { seq: 5, type: 'put', key: 'b', version: 2, value: 22 },
  ]);
  assert.equal(logLines(dir).length, 5);
  await s.close();
  const t = await openStore(dir);
  assert.deepEqual(t.keys(), ['b', 'c']);
  assert.equal(t.seq, 5);
  assert.deepEqual(t.get('b'), 22);
});

test('txn_rules', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  assert.deepEqual(await s.transact([]), []);
  assert.equal(s.seq, 1);
  const bad = [
    [[{ op: 'put', key: 'x', value: 1 }, { op: 'put', key: 'x', value: 2 }], 'E_ARG'],
    [[{ op: 'put', key: 'x', value: 1 }, { op: 'del', key: 'a' }, { op: 'put', key: 'a', value: 2 }], 'E_ARG'],
    [[{ op: 'put', key: 'x', value: 1 }, { op: 'upsert', key: 'y', value: 2 }], 'E_ARG'],
    [[{ op: 'put', key: 'x', value: 1 }, { op: 'del', key: 'missing' }], 'E_NOT_FOUND'],
    [[{ op: 'put', key: 'x', value: 1 }, { op: 'put', key: 'bad key', value: 2 }], 'E_KEY'],
    [[{ op: 'put', key: 'x', value: 1 }, { op: 'put', key: 'y', value: undefined }], 'E_VALUE'],
  ];
  for (const [ops, code] of bad) {
    await assert.rejects(s.transact(ops), (e) => e instanceof StoreError && e.code === code, `expected ${code}`);
  }
  assert.equal(s.seq, 1);
  assert.equal(s.has('x'), false);
  assert.equal(logLines(dir).length, 1);
  const evs = await s.transact([{ op: 'put', key: 'x', value: 1 }, { op: 'put', key: 'y', value: 2 }]);
  assert.deepEqual(evs.map((e) => e.seq), [2, 3]);
});
