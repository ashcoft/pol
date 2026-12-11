"""Conditional GET helpers for published feeds.

A generated feed is rebuilt on every request, so there is no stable
Last-Modified time to offer. An ETag over the serialised body is a reliable
validator instead: readers that send it back get a 304 and skip the transfer
when the feed has not changed.
"""

import re
from hashlib import sha256

# feedgenerator always writes <lastBuildDate> from latest_post_date(), which
# falls back to "now" for an item-less feed, and pol/feed.py stamps undated
# items with "now" too. Those timestamps say nothing about the content, so
# they are neutralised before hashing: otherwise the validator changes on
# every request and no reader ever gets a 304.
_VOLATILE_DATE = re.compile(rb'<(lastBuildDate|pubDate|dc:date)>[^<]*</\1>')


def feed_etag(body: bytes) -> bytes:
    """Return a strong validator for a serialised feed body."""
    canonical = _VOLATILE_DATE.sub(rb'<\1/>', body)
    return b'"' + sha256(canonical).hexdigest().encode('ascii') + b'"'


def split_entity_tags(value: bytes):
    """Split an ``If-None-Match`` value into its entity-tags.

    Entity-tags are opaque, so commas may appear inside the quoted string. A
    naive ``split(',')`` would invent tags that the client never sent.
    """
    tags = []
    current = bytearray()
    quoted = False

    for char in value:
        if char == 0x22:  # '"'
            quoted = not quoted
            current.append(char)
        elif char == 0x2C and not quoted:  # ','
            tag = bytes(current).strip()
            if tag:
                tags.append(tag)
            current = bytearray()
        else:
            current.append(char)

    tag = bytes(current).strip()
    if tag:
        tags.append(tag)

    return tags


def etag_matches(header, etag: bytes) -> bool:
    """Tell whether an ``If-None-Match`` value matches ``etag``.

    Handles comma-separated lists, weak validators (``W/"..."``, which compare
    equal under RFC 9110 weak comparison) and the ``*`` wildcard. ``*`` is a
    wildcard only as the entire field value, never as a list member.
    """
    if not header:
        return False

    if isinstance(header, str):
        header = header.encode('latin-1', 'ignore')

    value = header.strip()

    if value == b'*':
        return True

    for candidate in split_entity_tags(value):
        if candidate.startswith(b'W/'):
            candidate = candidate[2:]

        if candidate == etag:
            return True

    return False
