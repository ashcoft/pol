from pol.feedcache import etag_matches, feed_etag, split_entity_tags


def test_etag_is_a_stable_quoted_sha256():
    body = b'<?xml version="1.0"?><rss version="2.0"/>'
    etag = feed_etag(body)

    assert etag.startswith(b'"') and etag.endswith(b'"')
    assert len(etag) == 66
    assert etag == feed_etag(body)
    assert etag != feed_etag(body + b' ')


def test_etag_ignores_last_build_date():
    """feedgenerator derives lastBuildDate, and falls back to "now" when no item has a date."""
    first = (
        b'<rss><channel><lastBuildDate>Fri, 11 Dec 2026 15:00:00 +0000</lastBuildDate>'
        b'<item><title>a</title><pubDate>Fri, 11 Dec 2026 09:00:00 +0000</pubDate></item>'
        b'</channel></rss>'
    )
    second = first.replace(b'15:00:00', b'15:05:00')

    assert feed_etag(first) == feed_etag(second)


def test_etag_tracks_item_dates_and_content():
    """A corrected article date is a real change, so it must move the validator."""
    base = (
        b'<rss><channel><lastBuildDate>Fri, 11 Dec 2026 15:00:00 +0000</lastBuildDate>'
        b'<item><title>a</title><pubDate>Fri, 11 Dec 2026 09:00:00 +0000</pubDate></item>'
        b'</channel></rss>'
    )

    assert feed_etag(base) != feed_etag(base.replace(b'09:00:00', b'08:00:00'))
    assert feed_etag(base) != feed_etag(base.replace(b'<title>a</title>', b'<title>b</title>'))


def test_matches_exact_value_and_list():
    etag = feed_etag(b'feed')

    assert etag_matches(etag, etag)
    assert etag_matches(b'"other", ' + etag, etag)
    assert etag_matches(etag + b', "other"', etag)
    assert not etag_matches(b'"other"', etag)


def test_matches_weak_validator():
    etag = feed_etag(b'feed')

    assert etag_matches(b'W/' + etag, etag)


def test_wildcard_only_matches_standalone():
    etag = feed_etag(b'feed')

    assert etag_matches(b'*', etag)
    # '*' inside an opaque tag (or a list) is not a wildcard.
    assert not etag_matches(b'"a,*,b"', etag)
    assert not etag_matches(b'"other", *', etag)


def test_entity_tag_commas_are_not_separators():
    assert split_entity_tags(b'"a,*,b"') == [b'"a,*,b"']
    assert split_entity_tags(b'"a", "b,c"') == [b'"a"', b'"b,c"']
    assert split_entity_tags(b'W/"a,b", "c"') == [b'W/"a,b"', b'"c"']


def test_missing_header_never_matches():
    etag = feed_etag(b'x')

    assert not etag_matches(None, etag)
    assert not etag_matches(b'', etag)
    assert not etag_matches(b'   ', etag)


def test_etag_ignores_the_atom_feed_updated_time():
    first = (
        b'<feed><updated>2026-12-11T15:00:00Z</updated>'
        b'<entry><updated>2026-12-11T09:00:00Z</updated><title>a</title></entry></feed>'
    )
    second = first.replace(b'2026-12-11T15:00:00Z', b'2026-12-11T15:05:00Z')

    assert feed_etag(first, 'atom') == feed_etag(second, 'atom')


def test_etag_tracks_the_entry_updated_time():
    first = (
        b'<feed><updated>2026-12-11T15:00:00Z</updated>'
        b'<entry><updated>2026-12-11T09:00:00Z</updated><title>a</title></entry></feed>'
    )
    second = first.replace(b'2026-12-11T09:00:00Z', b'2026-12-11T08:00:00Z')

    assert feed_etag(first, 'atom') != feed_etag(second, 'atom')


def test_etag_keeps_json_updated_markup():
    """JSON content_html may contain literal <updated>; it must still be hashed."""
    first = b'{"content_html":"<updated>a</updated>"}'
    second = b'{"content_html":"<updated>b</updated>"}'

    assert feed_etag(first, 'json') != feed_etag(second, 'json')
