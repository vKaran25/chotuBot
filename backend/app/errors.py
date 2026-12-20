"""Public error contract without importing model/graph dependencies."""


class ChatError(Exception):
    """An error with a stable machine code and HTTP status."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message
