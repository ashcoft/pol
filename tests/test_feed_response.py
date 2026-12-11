"""Response headers for published feeds (conditional GET, gzip, formats)."""

import gzip

import pytest

pytest.importorskip("scrapy")

from scrapy.http import TextResponse

from pol.server import Downloader


class FakeHeaders:
    def __init__(self, values):
        self._values = values

    def getRawHeaders(self, name):
        return self._values


class FakeRequest:
    """Just enough of a Twisted request for ``Downloader.writeResponse``."""

    def __init__(self, if_none_match=None, header_lines=None, extra_headers=None):
        self.headers = {}
        self.code = 200
        self.body = b""
        self.finished = False
        self.client = type("Client", (), {"host": "127.0.0.1"})()
        self.extra_headers = extra_headers or {}

        lines = header_lines if header_lines is not None else (
            [if_none_match] if if_none_match else []
        )
        self.requestHeaders = FakeHeaders(lines)

    def getHeader(self, key):
        if isinstance(key, str):
            key = key.encode("latin-1")
        return self.extra_headers.get(key)

    def setHeader(self, key, value):
        self.headers[key] = value

    def setResponseCode(self, code):
        self.code = code

    def write(self, body):
        self.body += body

    def finish(self):
        self.finished = True


FEED_BODY = (
    '<rss version="2.0"><channel><title>t</title>'
    "<lastBuildDate>Fri, 11 Dec 2026 15:00:00 +0000</lastBuildDate>"
    "</channel></rss>"
)


def _scrapy_response():
    return TextResponse(
        url="https://example.test/page",
        body=b"<html><head><title>T</title></head><body></body></html>",
        encoding="utf-8",
    )


def _downloader(request, feed=True):
    downloader = Downloader.__new__(Downloader)
    downloader.request = request
    downloader.feed_config = {"id": 1, "uri": "https://example.test/page"} if feed else None
    downloader._decompress = lambda response: response
    downloader._is_bot_challenge = lambda body: False
    downloader.prepare_response_headers = lambda headers: {
        b"Content-Type": b"text/xml; charset=utf-8"
    }
    downloader.prepare_response_str = lambda *args, **kwargs: FEED_BODY
    return downloader


def test_feed_response_sets_etag_and_cache_control():
    request = FakeRequest()

    _downloader(request).writeResponse(_scrapy_response())

    assert request.code == 200
    assert request.headers[b"ETag"].startswith(b'"')
    assert request.headers[b"ETag"].endswith(b'"')
    assert request.headers[b"Cache-Control"] == b"public, max-age=60, must-revalidate"
    assert request.body == FEED_BODY.encode("utf-8")
    assert request.finished is True


def test_feed_response_answers_304_when_etag_matches():
    first = FakeRequest()
    _downloader(first).writeResponse(_scrapy_response())
    etag = first.headers[b"ETag"]

    second = FakeRequest(if_none_match=etag)
    _downloader(second).writeResponse(_scrapy_response())

    assert second.code == 304
    assert second.body == b""
    assert second.headers[b"ETag"] == etag
    assert second.finished is True


def test_matches_any_repeated_header_line():
    """getHeader() keeps only the last field line; all values must be read."""
    first = FakeRequest()
    _downloader(first).writeResponse(_scrapy_response())
    etag = first.headers[b"ETag"]

    second = FakeRequest(header_lines=[etag, b'"other"'])
    _downloader(second).writeResponse(_scrapy_response())

    assert second.code == 304


def test_bogus_etag_still_returns_the_body():
    request = FakeRequest(if_none_match=b'"nope"')

    _downloader(request).writeResponse(_scrapy_response())

    assert request.code == 200
    assert request.body == FEED_BODY.encode("utf-8")


def test_non_feed_response_has_no_etag():
    request = FakeRequest()

    _downloader(request, feed=False).writeResponse(_scrapy_response())

    assert b"ETag" not in request.headers
    assert b"Cache-Control" not in request.headers


def test_feed_response_gzips_when_accepted():
    request = FakeRequest(extra_headers={b"accept-encoding": b"gzip, br"})

    _downloader(request).writeResponse(_scrapy_response())

    assert request.headers[b"Content-Encoding"] == b"gzip"
    assert request.headers[b"Vary"] == b"Accept-Encoding"
    assert request.headers[b"Content-Length"] == str(len(request.body)).encode()
    assert gzip.decompress(request.body) == FEED_BODY.encode("utf-8")


def test_feed_response_stays_identity_without_gzip():
    request = FakeRequest()

    _downloader(request).writeResponse(_scrapy_response())

    assert b"Content-Encoding" not in request.headers
    assert request.body == FEED_BODY.encode("utf-8")


def test_feed_304_keeps_vary_header():
    first = FakeRequest(extra_headers={b"accept-encoding": b"gzip"})
    _downloader(first).writeResponse(_scrapy_response())
    etag = first.headers[b"ETag"]

    second = FakeRequest(if_none_match=etag, extra_headers={b"accept-encoding": b"gzip"})
    _downloader(second).writeResponse(_scrapy_response())

    assert second.code == 304
    assert second.headers[b"Vary"] == b"Accept-Encoding"
    assert b"Content-Encoding" not in second.headers


@pytest.mark.parametrize("fmt, content_type", [
    ("rss", b"text/xml; charset=utf-8"),
    ("atom", b"application/atom+xml; charset=utf-8"),
    ("json", b"application/feed+json; charset=utf-8"),
])
def test_feed_content_type_matches_format(fmt, content_type):
    request = FakeRequest()
    downloader = _downloader(request)
    downloader.feed_config["format"] = fmt

    downloader.writeResponse(_scrapy_response())

    assert request.headers[b"Content-Type"] == content_type


def test_feed_response_honors_gzip_q_zero():
    request = FakeRequest(extra_headers={b"accept-encoding": b"gzip;q=0, identity;q=1"})

    _downloader(request).writeResponse(_scrapy_response())

    assert b"Content-Encoding" not in request.headers
    assert request.body == FEED_BODY.encode("utf-8")


def test_gzip_and_identity_use_different_strong_etags():
    identity = FakeRequest()
    _downloader(identity).writeResponse(_scrapy_response())

    gzipped = FakeRequest(extra_headers={b"accept-encoding": b"gzip"})
    _downloader(gzipped).writeResponse(_scrapy_response())

    assert identity.headers[b"ETag"] != gzipped.headers[b"ETag"]
