"""A box for a Google Scholar page takes the person's link to it, and no other Google page."""

import pytest

from hireloop import profile


@pytest.mark.parametrize("url", ["https://scholar.google.com/citations?user=abc",
                                 "scholar.google.co.uk/citations?user=abc"])
def test_a_scholar_link_is_found(url):
    assert profile._site_name(profile.urlsplit(url if "//" in url else f"https://{url}").hostname) == "scholar"
    mine = profile.Profile.__new__(profile.Profile)
    object.__setattr__(mine, "facts", {"other_links": [url]})
    assert mine._link_of(profile._services("Google Scholar")).text == url


@pytest.mark.parametrize("url", ["https://docs.google.com/document/d/1", "https://google.com/x",
                                 "https://scholar.archive.org/abc"])
def test_no_other_page_stands_in_for_it(url):
    mine = profile.Profile.__new__(profile.Profile)
    object.__setattr__(mine, "facts", {"other_links": [url]})
    assert not hasattr(mine._link_of(profile._services("Google Scholar")), "text")
