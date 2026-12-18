// shared helpers for the hidden tests (copied next to them at grade time)
import { mkdtempSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
export const tempDir = () => mkdtempSync(join(tmpdir(), 'jls-hidden-'));
export const logLines = (dir) => {
  const p = join(dir, 'log.jsonl');
  if (!existsSync(p)) return [];
  return readFileSync(p, 'utf8').split('\n').filter((l) => l !== '').map((l) => JSON.parse(l));
};
export function cli(...args) {
  const p = spawnSync(process.execPath, [join(ROOT, 'bin', 'jls.js'), ...args], { encoding: 'utf8', timeout: 15000 });
  return { code: p.status, out: p.stdout, err: p.stderr };
}
export async function collect(iterable) {
  const out = [];
  for await (const ev of iterable) out.push(ev);
  return out;
}
