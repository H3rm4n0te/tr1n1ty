"""Where the database lives: --db PATH, else $APP_DB, else ./inventory.db."""
import os

DEFAULT_DB = "inventory.db"


def db_path(cli_value=None):
    if cli_value:
        return cli_value
    return os.environ.get("APP_DB") or DEFAULT_DB
