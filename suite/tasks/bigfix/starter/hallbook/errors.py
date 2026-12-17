"""Exception hierarchy. The CLI maps each class to a process exit code."""


class HallbookError(Exception):
    """Base class for every error the library raises on purpose."""
    exit_code = 1


class ValidationError(HallbookError):
    """Bad input: malformed value, out-of-range number, unknown option."""
    exit_code = 2


class NotFoundError(HallbookError):
    """A referenced room, customer, booking or promo code does not exist."""
    exit_code = 3


class ConflictError(HallbookError):
    """The request clashes with existing data (double booking, duplicate key)."""
    exit_code = 4


class PolicyError(HallbookError):
    """The request is well-formed but a business rule forbids it."""
    exit_code = 5


class StorageError(HallbookError):
    """The data directory is unreadable or a data file is corrupt."""
    exit_code = 6
