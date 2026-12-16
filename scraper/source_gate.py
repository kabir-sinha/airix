"""
source_gate.py
The only sources the collector may load: files inside scraper/mock_site/
(the bundled booking site) and http://127.0.0.1 (the same site served
locally). check_source() raises SourceNotAllowed for anything else, and the
collector calls it before every navigation and for every request the page
makes, so no other address is ever contacted.
"""

import os
from urllib.parse import unquote, urlsplit

MOCK_SITE_DIR = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_site"))
LOCAL_HOST = "127.0.0.1"


class SourceNotAllowed(ValueError):
    """The address is not the bundled booking site."""


def check_source(url):
    """Returns the URL if the collector may load it; raises SourceNotAllowed otherwise."""
    try:
        parts = urlsplit(url)
        hostname, _ = parts.hostname, parts.port      # .port raises on a malformed port
    except ValueError as error:          # malformed address, such as a bad port
        raise SourceNotAllowed(f"not an allowed source: {url!r}") from error
    scheme = parts.scheme.lower()

    if scheme == "file":
        if parts.netloc:
            raise SourceNotAllowed(f"file URL with a host is not allowed: {url!r}")
        path = os.path.realpath(unquote(parts.path))
        if os.path.commonpath([path, MOCK_SITE_DIR]) != MOCK_SITE_DIR:
            raise SourceNotAllowed(f"file outside scraper/mock_site: {url!r}")
        return url

    if scheme == "http":
        if hostname != LOCAL_HOST or parts.username is not None or parts.password is not None:
            raise SourceNotAllowed(f"only http://{LOCAL_HOST} is allowed: {url!r}")
        return url

    raise SourceNotAllowed(f"not an allowed source: {url!r}")


def is_allowed(url):
    try:
        check_source(url)
    except SourceNotAllowed:
        return False
    return True
