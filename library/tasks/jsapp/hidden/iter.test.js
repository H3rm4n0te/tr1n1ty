import { test } from 'node:test';
import assert from 'node:assert/strict';
import { openStore, StoreError } from '../../src/index.js';
import { tempDir, collect } from './_h.js';

async function filled() {
  const s = await openStore(tempDir());
  await s.put('a', 1);        // 1
  await s.put('b', 2);        // 2
  await s.del('a');           // 3
  await s.put('c', { x: 1 }); // 4
  await s.put('a', 5);        // 5
  await s.del('b');           // 6
  await s.put('d', [1]);      // 7
  return s;
}

const seqs = async (it) => (await collect(it)).map((e) => e.seq);

test('iter_order_and_filters', async () => {
  const s = await filled();
  assert.equal(typeof s.events, 'function');
  const all = await collect(s.events());
  assert.deepEqual(all.map((e) => e.seq), [1, 2, 3, 4, 5, 6, 7]);
  assert.deepEqual(all[3], { seq: 4, type: 'put', key: 'c', version: 1, value: { x: 1 } });
  assert.deepEqual(all[2], { seq: 3, type: 'del', key: 'a', version: 2 });
  assert.deepEqual(await seqs(s.events({})), [1, 2, 3, 4, 5, 6, 7]);
  assert.deepEqual(await seqs(s.events({ from: 3 })), [3, 4, 5, 6, 7]);
  assert.deepEqual(await seqs(s.events({ to: 4 })), [1, 2, 3, 4]);
  assert.deepEqual(await seqs(s.events({ from: 2, to: 6 })), [2, 3, 4, 5, 6]);
  assert.deepEqual(await seqs(s.events({ type: 'del' })), [3, 6]);
  assert.deepEqual(await seqs(s.events({ type: 'put', from: 4 })), [4, 5, 7]);
  assert.deepEqual(await seqs(s.events({ from: 5, to: 5 })), [5]);
  assert.deepEqual(await seqs(s.events({ from: 6, to: 2 })), []);
  assert.deepEqual(await seqs(s.events({ from: 100 })), []);
});

test('iter_fixed_at_start', async () => {
  const s = await filled();
  const seen = [];
  for await (const ev of s.events({ from: 5 })) {
    seen.push(ev.seq);
    if (ev.seq === 5) { await s.put('late', 1); await s.put('late2', 2); }
  }
  assert.deepEqual(seen, [5, 6, 7]);
  assert.deepEqual(await seqs(s.events({ from: 7 })), [7, 8, 9]);
  // created before the writes, iterated after: includes them (fixed at first next())
  const it = s.events({ from: 9 });
  await s.put('later', 3);
  assert.deepEqual(await seqs(it), [9, 10]);
});

test('iter_args_break_copies', async () => {
  const s = await filled();
  for (const opts of [{ type: 'set' }, { from: 0 }, { from: 1.5 }, { to: -1 }, { from: '2' }]) {
    await assert.rejects(async () => { for await (const _ of s.events(opts)) { /* nothing */ } },
      (e) => e instanceof StoreError && e.code === 'E_ARG', JSON.stringify(opts));
  }
  const got = [];
  for await (const ev of s.events()) {
    got.push(ev.seq);
    if (got.length === 2) break;
  }
  assert.deepEqual(got, [1, 2]);
  for await (const ev of s.events({ from: 4, to: 4 })) { ev.value.x = 999; ev.seq = 0; }
  assert.deepEqual(s.get('c'), { x: 1 });
  assert.deepEqual(await seqs(s.events({ from: 4, to: 4 })), [4]);
  assert.equal((await s.put('e', 1)).seq, 8);
});
