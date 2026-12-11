from pol.feedcache import etag_matches, feed_etag, split_entity_tags


def test_etag_is_a_stable_quoted_sha256():
    body = b'<?xml version="1.0"?><rss version="2.0"/>'
    etag = feed_etag(body)

    assert etag.startswith(b'"') and etag.endswith(b'"')
    assert len(etag) == 66
    assert etag == feed_etag(body)
    assert etag != feed_etag(body + b' ')


def test_etag_ignores_volatile_timestamps():
    """feedgenerator stamps empty feeds and undated items with "now"."""
    first = (
        b'<rss><channel><lastBuildDate>Fri, 11 Dec 2026 15:00:00 +0000</lastBuildDate>'
        b'<item><title>a</title><pubDate>Fri, 11 Dec 2026 15:00:00 +0000</pubDate></item>'
        b'</channel></rss>'
    )
    second = (
        b'<rss><channel><lastBuildDate>Fri, 11 Dec 2026 15:05:00 +0000</lastBuildDate>'
        b'<item><title>a</title><pubDate>Fri, 11 Dec 2026 15:05:00 +0000</pubDate></item>'
        b'</channel></rss>'
    )

    assert feed_etag(first) == feed_etag(second)
    assert feed_etag(first) != feed_etag(second.replace(b'<title>a</title>', b'<title>b</title>'))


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
