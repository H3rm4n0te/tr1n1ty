// Error classes. Every error the store throws on purpose is a StoreError with a `code`.
//   E_KEY        invalid key
//   E_VALUE      invalid value
//   E_NOT_FOUND  deleting a key that does not exist (or is already deleted)
//   E_CORRUPT    a complete log line that is not a valid event
//   E_ARG        invalid argument (transaction op, events() option)
//   E_CONFLICT   expectedVersion did not match (ConflictError)

export class StoreError extends Error {
  constructor(code, message) {
    super(message);
    this.name = 'StoreError';
    this.code = code;
  }
}

export class ConflictError extends StoreError {
  constructor(key, expectedVersion, actualVersion) {
    super('E_CONFLICT', `conflict on ${key}: expected version ${expectedVersion}, actual ${actualVersion}`);
    this.name = 'ConflictError';
    this.key = key;
    this.expectedVersion = expectedVersion;
    this.actualVersion = actualVersion;
  }
}
