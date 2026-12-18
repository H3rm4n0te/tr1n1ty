class TrackerError(Exception):
    """Any user-facing error. The CLI prints it as `error: <message>` and exits with code 1."""


class QueryError(TrackerError):
    """A bad query string. The CLI prints it as `error: <message> at column <N>` and exits with code 2."""

    def __init__(self, message, column):
        super().__init__(f"{message} at column {column}")
        self.message = message
        self.column = column
