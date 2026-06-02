"""Exceptions raised by external integration services."""


class SuperFlixError(Exception):
    """Base error for SuperFlix integration failures."""


class SuperFlixValidationError(SuperFlixError, ValueError):
    """Raised when local parameters cannot produce a valid SuperFlix request."""


class SuperFlixTimeoutError(SuperFlixError):
    """Raised when SuperFlix does not respond before the configured timeout."""


class SuperFlixConnectionError(SuperFlixError):
    """Raised when SuperFlix cannot be reached."""


class SuperFlixHTTPError(SuperFlixError):
    """Raised when SuperFlix returns an unsuccessful HTTP response."""


class SuperFlixResponseError(SuperFlixError):
    """Raised when SuperFlix returns malformed or unexpected data."""


class TmdbError(Exception):
    """Base error for TMDB integration failures."""


class TmdbValidationError(TmdbError, ValueError):
    """Raised when local parameters cannot produce a valid TMDB request."""


class TmdbTimeoutError(TmdbError):
    """Raised when TMDB does not respond before the configured timeout."""


class TmdbConnectionError(TmdbError):
    """Raised when TMDB cannot be reached."""


class TmdbHTTPError(TmdbError):
    """Raised when TMDB returns an unsuccessful HTTP response."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


class TmdbResponseError(TmdbError):
    """Raised when TMDB returns malformed or unexpected data."""


class PomfyError(Exception):
    """Base error for Pomfy integration failures."""


class PomfyValidationError(PomfyError, ValueError):
    """Raised when local parameters cannot produce a valid Pomfy request."""


class PomfyTimeoutError(PomfyError):
    """Raised when Pomfy does not respond before the configured timeout."""


class PomfyConnectionError(PomfyError):
    """Raised when Pomfy cannot be reached."""


class PomfyHTTPError(PomfyError):
    """Raised when Pomfy returns an unsuccessful HTTP response."""


class PomfyResponseError(PomfyError):
    """Raised when Pomfy returns malformed or unexpected data."""


class BetterFlixError(Exception):
    """Base error for BetterFlix integration failures."""


class BetterFlixValidationError(BetterFlixError, ValueError):
    """Raised when local parameters cannot produce a valid BetterFlix request."""


class BetterFlixTimeoutError(BetterFlixError):
    """Raised when BetterFlix does not respond before the configured timeout."""


class BetterFlixConnectionError(BetterFlixError):
    """Raised when BetterFlix cannot be reached."""


class BetterFlixHTTPError(BetterFlixError):
    """Raised when BetterFlix returns an unsuccessful HTTP response."""


class BetterFlixResponseError(BetterFlixError):
    """Raised when BetterFlix returns malformed or unexpected data."""
