// The append-only JSON-lines log: one event per line, each line ends with "\n".
import { appendFile, readFile, truncate } from 'node:fs/promises';
import { checkEvent } from './event.js';
import { StoreError } from './errors.js';
import { writeAtomic } from './snapshot.js';

export class EventLog {
  constructor(path) {
    this.path = path;
  }

  // Read every event. A crash can leave a last line without "\n"; that partial
  // line is dropped and cut off the file so the next append starts on a clean line.
  async readAll() {
    let text;
    try {
      text = await readFile(this.path, 'utf8');
    } catch (err) {
      if (err.code === 'ENOENT') return [];
      throw err;
    }
    const end = text.lastIndexOf('\n') + 1;
    if (end < text.length) {
      await truncate(this.path, Buffer.byteLength(text.slice(0, end)));
      text = text.slice(0, end);
    }
    const events = [];
    for (const [i, line] of text.split('\n').entries()) {
      if (line === '') continue;
      let ev;
      try {
        ev = JSON.parse(line);
      } catch {
        throw new StoreError('E_CORRUPT', `${this.path}: line ${i + 1} is not JSON`);
      }
      events.push(checkEvent(ev));
    }
    return events;
  }

  // Append events with a single write.
  async append(events) {
    const text = events.map((ev) => JSON.stringify(ev) + '\n').join('');
    await appendFile(this.path, text, 'utf8');
  }

  // Replace the whole log atomically (temp file + rename).
  async replace(events) {
    await writeAtomic(this.path, events.map((ev) => JSON.stringify(ev) + '\n').join(''));
  }
}
