"""Exception hierarchy. Catch ``CPDIntelError`` at the CLI boundary only."""


class CPDIntelError(Exception):
    """Base class for all expected, user facing errors."""


class ConfigError(CPDIntelError):
    """Invalid or missing configuration (settings, codebook, reference data)."""


class RegistryError(CPDIntelError):
    """The document registry or master sheet could not be read."""


class DownloadError(CPDIntelError):
    """A document could not be obtained from the web or the local repository."""


class ExtractionError(CPDIntelError):
    """Text could not be extracted from a document."""


class LLMError(CPDIntelError):
    """The language model call failed or returned an unusable response."""
