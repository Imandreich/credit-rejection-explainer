from __future__ import annotations


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str,
                 retryable: bool = False, fields: list | None = None,
                 retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.fields = fields or []
        self.retry_after = retry_after