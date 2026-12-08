"""The one error type the command line reports without a traceback."""


class GhgError(Exception):
    """A user-facing error: printed as ``ghg: error: <message>``, exit status 1."""
