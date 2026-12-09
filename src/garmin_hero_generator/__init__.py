"""Store hero images for Garmin watch faces."""

from importlib.metadata import PackageNotFoundError, version

# The installed distribution's version, so pyproject.toml is its only source.
try:
    __version__ = version("garmin-hero-generator")
except PackageNotFoundError:  # imported from a checkout that is not installed
    __version__ = "unknown"
