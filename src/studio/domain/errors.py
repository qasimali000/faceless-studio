"""How a job failure should be treated."""


class StudioError(Exception):
    """Base for expected failures. The message is shown to the user."""


class PermanentError(StudioError):
    """Retrying cannot help. Stop and tell a human."""


class RetryableError(StudioError):
    """Transient. Retry with backoff, up to the attempt limit."""


class WaitError(StudioError):
    """Nothing is wrong, it is just not ready. Does not use up an attempt."""

    def __init__(self, message: str, delay: float):
        super().__init__(message)
        self.delay = delay


class InvalidTransition(StudioError):
    pass
