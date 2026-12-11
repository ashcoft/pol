from pol.feedcache import etag_matches, feed_etag


def test_etag_is_a_stable_quoted_sha256():
    body = b'<?xml version="1.0"?><rss version="2.0"/>'
    etag = feed_etag(body)

    assert etag.startswith(b'"') and etag.endswith(b'"')
    assert len(etag) == 66
    assert etag == feed_etag(body)
    assert etag != feed_etag(body + b' ')


def test_matches_exact_value_and_list():
    etag = feed_etag(b'feed')

    assert etag_matches(etag, etag)
    assert etag_matches(b'"other", ' + etag, etag)
    assert etag_matches(etag + b', "other"', etag)
    assert not etag_matches(b'"other"', etag)


def test_matches_wildcard_and_weak_validator():
    etag = feed_etag(b'feed')

    assert etag_matches(b'*', etag)
    assert etag_matches(b'W/' + etag, etag)


def test_missing_header_never_matches():
    etag = feed_etag(b'x')

    assert not etag_matches(None, etag)
    assert not etag_matches(b'', etag)
    assert not etag_matches(b'   ', etag)
