import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cli, tempDir } from './_h.js';

test('cli_expect', () => {
  const d = tempDir();
  assert.deepEqual(cli(d, 'put', 'a', '1', '--expect', '0'), { code: 0, out: 'a v1 seq 1\n', err: '' });
  assert.deepEqual(cli(d, 'put', 'a', '{"x":2}', '--expect', '1'), { code: 0, out: 'a v2 seq 2\n', err: '' });
  assert.deepEqual(cli(d, 'put', 'a', '3', '--expect', '1'),
    { code: 3, out: '', err: 'error: conflict on a: expected version 1, actual 2\n' });
  assert.deepEqual(cli(d, 'del', 'a', '--expect', '5'),
    { code: 3, out: '', err: 'error: conflict on a: expected version 5, actual 2\n' });
  assert.deepEqual(cli(d, 'del', 'a', '--expect', '2'), { code: 0, out: 'a deleted v3 seq 3\n', err: '' });
  assert.deepEqual(cli(d, 'put', 'b', 'hi'), { code: 0, out: 'b v1 seq 4\n', err: '' });
  assert.equal(cli(d, 'get', 'b').out, '"hi"\n');
});

test('cli_history_compact_stats', () => {
  const d = tempDir();
  cli(d, 'put', 'a', '1');
  cli(d, 'put', 'b', 'two');
  cli(d, 'put', 'a', '{"x":[1,2]}');
  cli(d, 'del', 'a');
  assert.deepEqual(cli(d, 'history', 'a'),
    { code: 0, out: '1 put v1 1\n3 put v2 {"x":[1,2]}\n4 del v3\n', err: '' });
  assert.deepEqual(cli(d, 'history', 'zzz'), { code: 0, out: '', err: '' });
  assert.deepEqual(cli(d, 'stats'), { code: 0, out: 'keys: 1\nseq: 4\nlog events: 4\nsnapshot seq: 0\n', err: '' });
  assert.deepEqual(cli(d, 'compact'), { code: 0, out: 'compacted 4 events, snapshot at seq 4\n', err: '' });
  assert.deepEqual(cli(d, 'history', 'a'), { code: 0, out: '', err: '' });
  assert.deepEqual(cli(d, 'put', 'a', 'back', '--expect', '3'), { code: 0, out: 'a v4 seq 5\n', err: '' });
  assert.deepEqual(cli(d, 'stats'), { code: 0, out: 'keys: 2\nseq: 5\nlog events: 1\nsnapshot seq: 4\n', err: '' });
  assert.deepEqual(cli(d, 'history', 'a'), { code: 0, out: '5 put v4 "back"\n', err: '' });
  assert.equal(cli(d, 'get', 'b').out, '"two"\n');
});

test('cli_exit_codes', () => {
  const d = tempDir();
  cli(d, 'put', 'a', '1');
  const cases = [
    [['put', 'a', '2', '--expect'], 2],
    [['put', 'a', '2', '--expect', 'x'], 2],
    [['put', 'a', '2', '--expect', '-1'], 2],
    [['put', 'a', '2', '--expect', '1.5'], 2],
    [['history'], 2],
    [['history', 'a', 'b'], 2],
    [['stats', 'extra'], 2],
    [['compact', 'now'], 2],
    [['nope'], 2],
    [['put', 'bad key', '1'], 2],
    [['get', 'missing'], 1],
    [['del', 'missing'], 1],
    [['put', 'a', '2', '--expect', '0'], 3],
  ];
  for (const [args, code] of cases) {
    const r = cli(d, ...args);
    assert.equal(r.code, code, `${args.join(' ')} -> exit ${r.code} (want ${code}); stderr ${r.err}`);
    assert.equal(r.out, '', `${args.join(' ')}: stdout must be empty`);
    assert.match(r.err, /^error: [^\n]+\n$/, `${args.join(' ')}: one error line`);
  }
  assert.deepEqual(cli(d, 'stats'), { code: 0, out: 'keys: 1\nseq: 1\nlog events: 1\nsnapshot seq: 0\n', err: '' });
});
