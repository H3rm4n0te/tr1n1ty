"""Append-only audit log (``audit.log`` in the data directory, one JSON object per line)."""
import json
import os

from . import timeutil


class AuditLog:
    def __init__(self, path):
        self.path = path

    def record(self, action, entity_id, at, **details):
        entry = {"at": timeutil.format_utc(at), "action": action, "id": entity_id}
        entry.update(details)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def entries(self, action=None, entity_id=None):
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                if action and entry["action"] != action:
                    continue
                if entity_id and entry["id"] != entity_id:
                    continue
                out.append(entry)
        return out
