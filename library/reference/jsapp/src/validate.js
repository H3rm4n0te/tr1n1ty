import { StoreError } from './errors.js';

const KEY_RE = /^[A-Za-z0-9_.:-]{1,200}$/;

export function validateKey(key) {
  if (typeof key !== 'string' || !KEY_RE.test(key)) {
    throw new StoreError('E_KEY', `invalid key: ${JSON.stringify(key)}`);
  }
}

export function validateValue(value) {
  if (value === undefined || typeof value === 'function' || typeof value === 'symbol' || typeof value === 'bigint') {
    throw new StoreError('E_VALUE', 'value must be JSON-serialisable');
  }
  if (typeof value === 'number' && !Number.isFinite(value)) {
    throw new StoreError('E_VALUE', 'value must be a finite number');
  }
}
