"""Application errors. The CLI prints `error: <message>` to stderr and exits with `code`."""


class AppError(Exception):
    code = 1

    def __init__(self, message, code=None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class NotFound(AppError):
    pass


class ValidationError(AppError):
    pass


class StockError(AppError):
    pass
