import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, writeFileSync, readFileSync, copyFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { openStore } from '../../src/index.js';
import { tempDir, logLines, collect } from './_h.js';

function rng(seed) {
  let x = seed;
  return () => { x = (x * 1103515245 + 12345) % 2147483648; return x / 2147483648; };
}

async function stateOf(s, keys) {
  const out = {};
  for (const k of keys) out[k] = { has: s.has(k), value: s.get(k), version: s.version(k) };
  return { seq: s.seq, keys: s.keys(), per: out };
}

test('compact_replay_equivalence', async () => {
  const plain = tempDir(), comp = tempDir();
  let a = await openStore(plain), b = await openStore(comp);
  const r = rng(42);
  const keys = ['k0', 'k1', 'k2', 'k3', 'k4', 'k5'];
  for (let i = 0; i < 120; i++) {
    const k = keys[Math.floor(r() * keys.length)];
    const doDel = r() < 0.25 && a.has(k);
    if (doDel) { await a.del(k); await b.del(k); }
    else { const v = { i, tag: k, list: [i, i * 2] }; await a.put(k, v); await b.put(k, v); }
    if (i % 37 === 36) {
      await b.compact();
      await b.close();
      b = await openStore(comp);
    }
  }
  await a.close(); await b.close();
  a = await openStore(plain); b = await openStore(comp);
  assert.deepEqual(await stateOf(b, keys), await stateOf(a, keys));
  assert.ok(existsSync(join(comp, 'snapshot.json')), 'no snapshot.json');
  const st = b.stats();
  assert.equal(st.seq, 120);
  assert.equal(st.snapshotSeq, 111);
  assert.equal(st.logEvents, 9);
  assert.equal(st.keys, a.keys().length);
  assert.deepEqual(a.stats(), { keys: a.keys().length, seq: 120, logEvents: 120, snapshotSeq: 0 });
});

test('compact_continues', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  await s.put('a', 2);
  await s.put('b', 'x');
  await s.del('b');
  await s.put('c', null);
  const res = await s.compact();
  assert.deepEqual(res, { folded: 5, seq: 5 });
  assert.deepEqual(readdirSync(dir).filter((f) => f.endsWith('.tmp')), []);
  assert.deepEqual(logLines(dir), []);
  const snap = JSON.parse(readFileSync(join(dir, 'snapshot.json'), 'utf8'));
  assert.equal(snap.seq, 5);
  assert.equal(snap.entries.a.version, 2);
  assert.deepEqual(snap.entries.a.value, 2);
  assert.ok(!snap.entries.a.deleted);
  assert.equal(snap.entries.b.version, 2);
  assert.equal(snap.entries.b.deleted, true);
  assert.equal(snap.entries.c.version, 1);
  assert.equal(snap.entries.c.value, null);
  assert.ok(!snap.entries.c.deleted);
  assert.deepEqual(s.history('a'), []);
  assert.deepEqual(await s.compact(), { folded: 0, seq: 5 });
  assert.deepEqual(await s.put('b', 'again'), { seq: 6, type: 'put', key: 'b', version: 3, value: 'again' });
  await s.close();
  const t = await openStore(dir);
  assert.equal(t.version('a'), 2);
  assert.deepEqual(t.get('c'), null);
  assert.equal(t.has('c'), true);
  assert.deepEqual(t.history('b').map((e) => e.seq), [6]);
  assert.deepEqual((await collect(t.events())).map((e) => e.seq), [6]);
  assert.deepEqual(t.stats(), { keys: 3, seq: 6, logEvents: 1, snapshotSeq: 5 });
  assert.equal((await t.put('a', 3)).seq, 7);
});

test('compact_tmp_files_ignored', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  await s.put('b', 2);
  await s.compact();
  await s.put('a', 11);
  await s.close();
  // a crash in a later compaction left half-written temp files behind
  writeFileSync(join(dir, 'snapshot.json.tmp'), '{"seq": 99, "entries": {"a": {"vers');
  writeFileSync(join(dir, 'log.jsonl.tmp'), '{"seq":100,"type":"put","key":"zz","version":1,"value":1}\n{"se');
  const t = await openStore(dir);
  assert.deepEqual(t.get('a'), 11);
  assert.deepEqual(t.get('b'), 2);
  assert.equal(t.has('zz'), false);
  assert.equal(t.seq, 3);
  assert.deepEqual(t.stats(), { keys: 2, seq: 3, logEvents: 1, snapshotSeq: 2 });
  await t.put('c', 3);
  assert.deepEqual(await t.compact(), { folded: 2, seq: 4 });
  assert.deepEqual(readdirSync(dir).filter((f) => f.endsWith('.tmp')), []);
  await t.close();
  const u = await openStore(dir);
  assert.deepEqual(u.keys(), ['a', 'b', 'c']);
  assert.equal(u.seq, 4);
});

test('compact_crash_between_renames', async () => {
  const dir = tempDir();
  const s = await openStore(dir);
  await s.put('a', 1);
  await s.put('a', 2);
  await s.put('b', 1);
  await s.del('b');
  await s.close();
  const oldLog = readFileSync(join(dir, 'log.jsonl'));
  const s2 = await openStore(dir);
  await s2.compact();
  await s2.close();
  // simulate a crash after snapshot.json was renamed into place but before the log was replaced
  writeFileSync(join(dir, 'log.jsonl'), oldLog);
  writeFileSync(join(dir, 'log.jsonl.tmp'), '');
  const t = await openStore(dir);
  assert.equal(t.version('a'), 2);
  assert.equal(t.version('b'), 2);
  assert.equal(t.has('b'), false);
  assert.equal(t.seq, 4);
  assert.deepEqual(t.history('a'), []);
  assert.deepEqual(await collect(t.events()), []);
  const ev = await t.put('b', 'new');
  assert.equal(ev.seq, 5);
  assert.equal(ev.version, 3);
  await t.close();
  const u = await openStore(dir);
  assert.equal(u.seq, 5);
  assert.equal(u.version('a'), 2);
  assert.deepEqual(u.get('b'), 'new');
});
