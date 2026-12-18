import os

DEFAULT_DB = "tracker.json"
STORE_VERSION = 1


def default_db():
    """Path of the data file: $TRACKER_DB if set, else tracker.json in the current directory."""
    return os.environ.get("TRACKER_DB", DEFAULT_DB)
