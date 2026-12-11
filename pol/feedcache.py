"""Conditional GET helpers for published feeds.

A generated feed is rebuilt on every request, so there is no stable
Last-Modified time to offer. An ETag over the serialised body is a reliable
validator instead: readers that send it back get a 304 and skip the transfer
when the feed has not changed.
"""

from hashlib import sha256


def feed_etag(body: bytes) -> bytes:
    """Return a strong validator for a serialised feed body."""
    return b'"' + sha256(body).hexdigest().encode('ascii') + b'"'


def etag_matches(header, etag: bytes) -> bool:
    """Tell whether an ``If-None-Match`` value matches ``etag``.

    Handles comma-separated lists, the ``*`` wildcard, and weak validators
    (``W/"..."``), which compare equal under RFC 9110 weak comparison.
    """
    if not header:
        return False

    for candidate in header.split(b','):
        candidate = candidate.strip()

        if candidate == b'*':
            return True

        if candidate.startswith(b'W/'):
            candidate = candidate[2:]

        if candidate == etag:
            return True

    return False
