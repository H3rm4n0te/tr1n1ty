#!/usr/bin/env node
// jls DIR COMMAND [ARGS]   -- command-line front end for jlstore
import { openStore, StoreError } from '../src/index.js';
import {
  formatCompact, formatDel, formatHistoryLine, formatPut, formatStats, formatValue, parseValue,
} from '../src/format.js';

const USAGE = 'usage: jls DIR put KEY VALUE [--expect N] | get KEY | del KEY [--expect N] | history KEY | compact | stats';

class UsageError extends Error {}

function need(args, n) {
  if (args.length !== n) throw new UsageError(USAGE);
}

// Split off a trailing "--expect N".
function takeExpect(args) {
  const i = args.indexOf('--expect');
  if (i === -1) return [args, undefined];
  if (i !== args.length - 2 || !/^\d+$/.test(args[i + 1])) throw new UsageError('--expect needs an integer >= 0');
  return [args.slice(0, i), Number(args[i + 1])];
}

async function main(argv) {
  const [dir, cmd, ...rest] = argv;
  if (!dir || !cmd) throw new UsageError(USAGE);
  const commands = {
    async put(store) {
      const [args, expectedVersion] = takeExpect(rest);
      need(args, 2);
      return formatPut(await store.put(args[0], parseValue(args[1]), { expectedVersion }));
    },
    async get(store) {
      need(rest, 1);
      if (!store.has(rest[0])) throw new StoreError('E_NOT_FOUND', `key not found: ${rest[0]}`);
      return formatValue(store.get(rest[0]));
    },
    async del(store) {
      const [args, expectedVersion] = takeExpect(rest);
      need(args, 1);
      return formatDel(await store.del(args[0], { expectedVersion }));
    },
    async history(store) {
      need(rest, 1);
      return store.history(rest[0]).map(formatHistoryLine).join('\n');
    },
    async compact(store) {
      need(rest, 0);
      return formatCompact(await store.compact());
    },
    async stats(store) {
      need(rest, 0);
      return formatStats(store.stats());
    },
  };
  if (!Object.hasOwn(commands, cmd)) throw new UsageError(`unknown command: ${cmd}`);
  const store = await openStore(dir);
  try {
    const out = await commands[cmd](store);
    if (out) process.stdout.write(out + '\n');
  } finally {
    await store.close();
  }
}

// Exit codes: 0 ok, 1 key not found, 2 usage error or invalid key/value, 3 conflict, 4 any other error.
function exitCode(err) {
  if (err instanceof UsageError) return 2;
  if (err instanceof StoreError) {
    return { E_NOT_FOUND: 1, E_KEY: 2, E_VALUE: 2, E_CONFLICT: 3 }[err.code] ?? 4;
  }
  return 4;
}

main(process.argv.slice(2)).catch((err) => {
  process.stderr.write(`error: ${err.message}\n`);
  process.exitCode = exitCode(err);
});
