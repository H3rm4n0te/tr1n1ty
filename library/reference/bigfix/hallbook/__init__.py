"""hallbook - room booking, pricing and reporting for a multi-room event venue.

The public entry point is :class:`hallbook.app.App`, which wires the JSON storage, the
repositories, the in-memory availability index and the services together. See README.md
for the business rules every module must follow.
"""

__version__ = "2.4.1"

from .app import App  # noqa: E402,F401
