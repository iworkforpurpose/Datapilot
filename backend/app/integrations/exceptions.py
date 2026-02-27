class IntegrationError(Exception):
    """Base class for all integration errors."""


class TokenRefreshError(IntegrationError):
    """OAuth token refresh failed."""


class IntegrationConnectionError(IntegrationError):
    """A provider connection check failed."""


class DataFetchError(IntegrationError):
    """Provider API fetch failed."""


class RateLimitError(IntegrationError):
    """Provider API rate limit was hit."""

    def __init__(self, message: str, retry_after_seconds: int = 60) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
