"""Isolate HTTP traffic and download locations across the offline suite."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.response import HTTPResponse

from subtitles_downloader import storage

from .helpers import ARCHIVE, FIRST, FIXTURES, MOVIE, SEARCH, SRT, Pages, archive


@pytest.fixture(autouse=True)
def pages(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pages:
    """Serve local HTTP responses and keep downloads in a temporary directory.

    Args:
        monkeypatch: Restores the HTTP adapter and download path after the test.
        tmp_path: The test's download directory.

    Returns:
        Pages: A mapping of URLs to response bytes, status codes or request errors.
    """
    routes: Pages = {
        SEARCH: (FIXTURES / "search.html").read_bytes(),
        MOVIE: (FIXTURES / "movie.html").read_bytes(),
        FIRST: (FIXTURES / "detail.html").read_bytes(),
        ARCHIVE: archive({"Dune.srt": SRT}),
    }

    def send(
        adapter: HTTPAdapter, request: requests.PreparedRequest, **_: object
    ) -> requests.Response:
        """Serve a configured URL through the Requests adapter.

        Returns:
            requests.Response: A streaming response backed by the local fixture.

        Raises:
            AssertionError: If the test did not register the requested URL.
            requests.RequestException: If the route simulates a network failure.
        """
        assert request.url in routes, f"Unexpected request to {request.url}"
        result = routes[request.url]
        if isinstance(result, requests.RequestException):
            raise result
        body = result if isinstance(result, bytes) else b""
        status = result if isinstance(result, int) else 200
        raw = HTTPResponse(body=io.BytesIO(body), status=status, preload_content=False)
        return adapter.build_response(request, raw)

    monkeypatch.setattr(HTTPAdapter, "send", send)
    monkeypatch.setattr(storage, "get_download_path", lambda: tmp_path)
    return routes
