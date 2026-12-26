"""Isolate HTTP traffic and download locations across the offline suite."""

from __future__ import annotations

import io
from http.client import HTTPSConnection
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.response import HTTPResponse

from movie2subs import storage

from .helpers import ARCHIVE, FIRST, FIXTURES, MOVIE, SEARCH, SRT, Pages, archive


@pytest.fixture(autouse=True)
def pages(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pages:
    """Serve local HTTP responses and keep downloads in a temporary directory.

    Args:
        monkeypatch: Restores both HTTP transports and the download path after the test.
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

    def response(url: str) -> tuple[int, bytes]:
        """Look up one exact request in the local fixtures.

        Returns:
            tuple[int, bytes]: HTTP status and body for the requested resource.

        Raises:
            AssertionError: If the test did not register the requested URL.
            OSError: If the route simulates a network failure.
        """
        assert url in routes, f"Unexpected request to {url}"
        result = routes[url]
        if isinstance(result, OSError):
            raise result
        return (result, b"") if isinstance(result, int) else (200, result)

    def connect(connection: HTTPSConnection) -> None:
        """Serve the HTML request at the socket boundary so site2md parses the response."""
        socket = Mock()

        def send_headers(data: bytes) -> None:
            """Answer the HTTP request line with a local HTML response."""
            target = data.split(b" ", 2)[1].decode("ascii")
            status, body = response(f"https://{connection.host}{target}")
            headers = f"HTTP/1.1 {status} Test\r\nContent-Type: text/html\r\n\r\n"
            socket.makefile.return_value = io.BytesIO(headers.encode("ascii") + body)

        socket.sendall.side_effect = send_headers
        connection.sock = socket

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
        assert request.url is not None
        status, body = response(request.url)
        raw = HTTPResponse(body=io.BytesIO(body), status=status, preload_content=False)
        return adapter.build_response(request, raw)

    monkeypatch.setattr(HTTPSConnection, "connect", connect)
    monkeypatch.setattr(HTTPAdapter, "send", send)
    monkeypatch.setattr(storage, "get_download_path", lambda: tmp_path)
    return routes
