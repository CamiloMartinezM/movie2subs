"""Expected failures that the downloader can explain to the viewer."""


class DownloadError(Exception):
    """Report a failed search, download or save operation."""


class YifyError(DownloadError):
    """Report a failed request or an unexpected YIFY page."""


class ArchiveError(DownloadError):
    """Report an invalid, unsafe or unusable subtitle archive."""
