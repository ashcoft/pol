"""Conditional GET helpers for published feeds.

A generated feed is rebuilt on every request, so there is no stable
Last-Modified time to offer. An ETag over the serialised body is a reliable
validator instead: readers that send it back get a 304 and skip the transfer
when the feed has not changed.
"""

import re
from hashlib import sha256

# feedgenerator always writes <lastBuildDate> from latest_post_date(), which
# falls back to "now" for a feed whose items carry no date. It is derived
# metadata, so it is neutralised before hashing; item dates are left alone, so
# a corrected article date still changes the validator.
_VOLATILE_DATE = re.compile(rb'<lastBuildDate>[^<]*</lastBuildDate>')
# Atom derives the feed-level <updated> from the same fallback. Item-level
# <updated> elements are real data, so only the first occurrence is neutralised.
_FEED_UPDATED = re.compile(rb'<updated>[^<]*</updated>')


def feed_etag(body: bytes, fmt: str = 'rss') -> bytes:
    """Return a strong validator for a serialised feed body.

    Only Atom has a derived feed-level ``<updated>``; JSON Feed bodies keep
    literal ``<updated>`` markup inside ``content_html``, so they must be hashed
    unchanged or two different posts can share an ETag.
    """
    canonical = _VOLATILE_DATE.sub(b'<lastBuildDate/>', body)
    if fmt == 'atom':
        canonical = _FEED_UPDATED.sub(b'<updated/>', canonical, count=1)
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
