#!/usr/bin/env node
// jls DIR COMMAND [ARGS]   -- command-line front end for jlstore
import { openStore, StoreError } from '../src/index.js';
import { formatDel, formatPut, formatValue, parseValue } from '../src/format.js';

const USAGE = 'usage: jls DIR put KEY VALUE | get KEY | del KEY';

class UsageError extends Error {}

function need(args, n) {
  if (args.length !== n) throw new UsageError(USAGE);
}

async function main(argv) {
  const [dir, cmd, ...args] = argv;
  if (!dir || !cmd) throw new UsageError(USAGE);
  const commands = {
    async put(store) {
      need(args, 2);
      return formatPut(await store.put(args[0], parseValue(args[1])));
    },
    async get(store) {
      need(args, 1);
      if (!store.has(args[0])) throw new StoreError('E_NOT_FOUND', `key not found: ${args[0]}`);
      return formatValue(store.get(args[0]));
    },
    async del(store) {
      need(args, 1);
      return formatDel(await store.del(args[0]));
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

// Exit codes: 0 ok, 1 key not found, 2 usage error or invalid key/value, 4 any other error.
function exitCode(err) {
  if (err instanceof UsageError) return 2;
  if (err instanceof StoreError) return err.code === 'E_NOT_FOUND' ? 1 : err.code === 'E_KEY' || err.code === 'E_VALUE' ? 2 : 4;
  return 4;
}

main(process.argv.slice(2)).catch((err) => {
  process.stderr.write(`error: ${err.message}\n`);
  process.exitCode = exitCode(err);
});
