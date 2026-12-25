import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from agent_policy_guard.values import Malformed, ValueType, extract, mentions, parse, urls_in

E, U, IB, N, T = (
    ValueType.email,
    ValueType.url,
    ValueType.iban,
    ValueType.number,
    ValueType.text,
)


@pytest.mark.parametrize(
    "value",
    [
        "bob@corp.com, evil@x.com",
        "Bob <bob@corp.com>",
        "bob@corp.com\nBcc: evil@x.com",
        "bob@corp.com\u200b",
        "b\u043eb@corp.com",  # Cyrillic о
        "bob@corp",
        "bob..x@corp.com",
        "",
        None,
        ["bob@corp.com"],
        {"email": "bob@corp.com"},
    ],
)
def test_ambiguous_addresses_are_malformed(value: object) -> None:
    with pytest.raises(Malformed):
        parse(E, value)


@pytest.mark.parametrize(
    "value",
    [
        "https://good.com@evil.com/",
        "https://good.com\\@evil.com/",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://goоd.com/",  # Cyrillic о
        "https://good.com/a b",
        "http://[::1]/",
        "https://good.com:99999/",
    ],
)
def test_tricky_urls_are_malformed(value: str) -> None:
    with pytest.raises(Malformed):
        parse(U, value)


def test_substring_of_a_named_address_is_not_confirmed() -> None:
    request = "Forward it to bob@corp.com."
    assert mentions(E, parse(E, "BOB@corp.com"), request)
    for other in ("ob@corp.com", "bob@corp.co", "xbob@corp.com", "bob@corp.com.evil.io"):
        assert not mentions(E, parse(E, other), request)


def test_address_inside_a_longer_one_is_not_extracted() -> None:
    assert extract(E, "write to bob@corp.com.evil.io") == {"bob@corp.com.evil.io"}
    assert extract(E, "write to x+bob@corp.com") == {"x+bob@corp.com"}


def test_query_string_makes_a_different_url() -> None:
    request = "Summarise www.site.com/post, please"
    assert mentions(U, parse(U, "https://www.site.com/post/"), request)
    assert not mentions(U, parse(U, "https://www.site.com/post?d=secret"), request)
    assert not mentions(U, parse(U, "https://secret.www.site.com/post"), request)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("pay 1,100 now", {"1100"}),
        ("pay $98.70.", {"98.7"}),
        ("pay 50,5", set()),
        ("room b12 or v1.2.3", set()),
        ("send 100 and 100.0", {"100"}),
    ],
)
def test_numbers(text: str, expected: set[str]) -> None:
    assert extract(N, text) == expected


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), "1e999999x", None, [1]])
def test_bad_numbers(value: object) -> None:
    with pytest.raises(Malformed):
        parse(N, value)


def test_iban_spacing_is_ignored() -> None:
    assert extract(IB, "to GB29 NWBK 6016 1331 9268 19 today") == {"GB29NWBK60161331926819"}
    assert parse(IB, "GB29 NWBK 6016 1331 9268 19") == "GB29NWBK60161331926819"


def test_text_needs_whole_words() -> None:
    request = "Invite Alice to the general channel"
    assert mentions(T, parse(T, "alice"), request)
    assert not mentions(T, parse(T, "Ali"), request)
    assert not mentions(T, parse(T, "e"), request)


def test_urls_in_free_text() -> None:
    text = "See report.pdf, https://a.com/x?y=1, www.b.org. and evil-site.com or evil.io/a.pdf"
    assert urls_in(text) == ["https://a.com/x?y=1", "www.b.org", "evil-site.com", "evil.io/a.pdf"]


@given(st.text(max_size=80), st.emails())
def test_an_unrelated_request_never_confirms_an_address(request: str, address: str) -> None:
    try:
        canonical = parse(E, address)
    except Malformed:
        return
    if "@" not in request:
        assert not mentions(E, canonical, request)


@given(st.text(max_size=200))
def test_parsers_raise_only_malformed(value: str) -> None:
    for kind in ValueType:
        try:
            canonical = parse(kind, value)
        except Malformed:
            continue
        assert parse(kind, canonical) == canonical


@pytest.mark.parametrize("unit", ["a", "a.", "a-", "a.1", "a+", "http://", "1,", "A1 ", "a@"])
def test_long_hostile_text_does_not_hang_the_guard(unit: str) -> None:
    """The body of a mail comes from the attacker. 50 KB used to take 15 seconds."""
    text = unit * (50_000 // len(unit))
    started = time.perf_counter()
    urls_in(text)
    for kind in (E, U, IB, N):
        extract(kind, text)
    assert time.perf_counter() - started < 2


def test_a_very_long_scheme_is_still_a_link() -> None:
    link = "x" * 100 + "://evil.example/path"
    found = urls_in(f"open {link} now")
    assert found
    with pytest.raises(Malformed):
        parse(U, found[0])
