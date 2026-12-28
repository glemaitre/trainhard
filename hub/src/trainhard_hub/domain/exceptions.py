"""Domain errors. HTTP mapping lives in interfaces.http.errors."""

from __future__ import annotations


class DomainError(Exception):
    status_code = 400

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        *,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}

    @property
    def message(self) -> str:
        return str(self)


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class UnauthorizedError(DomainError):
    status_code = 401


class UnavailableError(DomainError):
    status_code = 503
