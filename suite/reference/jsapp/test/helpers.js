import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');

export function tempDir() {
  return mkdtempSync(join(tmpdir(), 'jls-test-'));
}

export function cli(...args) {
  const p = spawnSync(process.execPath, [join(ROOT, 'bin', 'jls.js'), ...args], { encoding: 'utf8' });
  return { code: p.status, out: p.stdout, err: p.stderr };
}
