class AdoError(Exception):
    """Base class for errors raised by AdoClient. Never contains response bodies."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class AdoAuthError(AdoError):
    """Azure DevOps did not accept the credentials (401, redirect to sign-in)."""


class AdoPermissionError(AdoError):
    """The caller is authenticated but not allowed to do this (403)."""


class AdoNotFoundError(AdoError):
    """The resource does not exist or the caller cannot see it (404)."""


class AdoThrottledError(AdoError):
    """Azure DevOps is rate limiting the caller (429)."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(message, status_code)
        self.retry_after = retry_after


class AdoUnavailableError(AdoError):
    """Azure DevOps could not be reached or failed on its side (5xx, network)."""
