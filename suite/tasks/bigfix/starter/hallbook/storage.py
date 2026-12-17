"""JSON-file storage.

One file per collection in the data directory (``rooms.json``, ``customers.json``,
``bookings.json``, ``promos.json``). Each file holds::

    {"next_id": 7, "records": {"B0001": {...}, ...}}

Every public method re-reads the file, so two processes see each other's committed
writes. Writes are atomic (temporary file + ``os.replace``). The store does no caching;
caching is the repositories' job (see repository.py).
"""
import json
import os
import tempfile

from . import config
from .errors import StorageError

COLLECTIONS = ("rooms", "customers", "bookings", "promos")


class JsonStore:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    # -- low level -------------------------------------------------------------------------
    def _path(self, collection):
        if collection not in COLLECTIONS:
            raise StorageError(f"unknown collection {collection!r}")
        return os.path.join(self.root, f"{collection}.json")

    def _read(self, collection):
        path = self._path(collection)
        if not os.path.exists(path):
            return {"next_id": 1, "records": {}}
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            raise StorageError(f"cannot read {path}: {exc}") from None
        if not isinstance(data, dict) or "records" not in data:
            raise StorageError(f"{path} is not a hallbook data file")
        data.setdefault("next_id", 1)
        return data

    def _write(self, collection, data):
        path = self._path(collection)
        fd, tmp = tempfile.mkstemp(prefix=f".{collection}-", suffix=".json", dir=self.root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, sort_keys=True)
                fh.write("\n")
            os.replace(tmp, path)
        except OSError as exc:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise StorageError(f"cannot write {path}: {exc}") from None

    # -- records ---------------------------------------------------------------------------
    def all(self, collection):
        """All records of a collection as fresh dicts, ordered by key."""
        records = self._read(collection)["records"]
        return [dict(records[k]) for k in sorted(records)]

    def get(self, collection, key):
        rec = self._read(collection)["records"].get(key)
        return dict(rec) if rec is not None else None

    def put(self, collection, key, record):
        """Insert or overwrite the record stored under ``key``."""
        data = self._read(collection)
        data["records"][key] = dict(record)
        self._write(collection, data)

    def insert(self, collection, record):
        """Store a new record under a generated id (``B0001`` ...) and return the id."""
        data = self._read(collection)
        prefix = config.ID_PREFIX[collection]
        new_id = f"{prefix}{data['next_id']:0{config.ID_WIDTH}d}"
        data["next_id"] += 1
        rec = dict(record)
        rec["id"] = new_id
        data["records"][new_id] = rec
        self._write(collection, data)
        return new_id

    def delete(self, collection, key):
        data = self._read(collection)
        if data["records"].pop(key, None) is not None:
            self._write(collection, data)
            return True
        return False

    def count(self, collection):
        return len(self._read(collection)["records"])
