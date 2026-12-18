import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cli, tempDir } from './helpers.js';

test('cli put and get', () => {
  const dir = tempDir();
  assert.deepEqual(cli(dir, 'put', 'a', '{"x":1}'), { code: 0, out: 'a v1 seq 1\n', err: '' });
  assert.deepEqual(cli(dir, 'put', 'b', 'hello'), { code: 0, out: 'b v1 seq 2\n', err: '' });
  assert.equal(cli(dir, 'get', 'a').out, '{"x":1}\n');
  assert.equal(cli(dir, 'get', 'b').out, '"hello"\n');
});

test('cli del and missing keys', () => {
  const dir = tempDir();
  cli(dir, 'put', 'a', '1');
  assert.equal(cli(dir, 'del', 'a').out, 'a deleted v2 seq 2\n');
  assert.deepEqual(cli(dir, 'get', 'a'), { code: 1, out: '', err: 'error: key not found: a\n' });
  assert.equal(cli(dir, 'del', 'a').code, 1);
});

test('cli usage errors exit 2', () => {
  const dir = tempDir();
  assert.equal(cli(dir, 'frobnicate').code, 2);
  assert.equal(cli(dir, 'put', 'a').code, 2);
  assert.equal(cli(dir, 'put', 'bad key', '1').code, 2);
  assert.match(cli(dir).err, /^error: /);
});
