"""
check_static_site.py
Checks the static GitHub Pages build (frontend/out/) before it is published
and prints each problem as "file: rule". Fails on:
- an http(s) URL that is not allowed (see below);
- googleapis, gstatic, 127.0.0.1, a home-folder path (macOS or Linux) or
  NEXT_PUBLIC_ anywhere;
- "localhost" outside _next/static/;
- a .map file;
- C2PA, JUMBF, Exif or XMP anywhere;
- an HTML page whose first tag in <head> is not the Content-Security-Policy.

Allowed URLs:
- our own links: github.com/kabir-sinha/airix, kabir-sinha.github.io and
  docs.github.com;
- the source link for the official CPI series, exactly
  https://esankhyiki.mospi.gov.in (a link only; nothing is fetched from it);
- the SVG namespace inside an .svg file;
- inside _next/static/ only, the exact strings below, which are text in the
  bundled libraries (XML namespaces, error-help links, and the URL polyfill's
  licence link and test strings); none of them is fetched.

    python3 scripts/check_static_site.py frontend/out
"""

import re
import sys
from pathlib import Path

URL = re.compile(rb"https?://[^\s\"'<>()\\`]+")
OWN_LINK = re.compile(rb"^https://(github\.com/kabir-sinha/airix|kabir-sinha\.github\.io|docs\.github\.com)([/#?]|$)")
SOURCE_LINKS = {b"https://esankhyiki.mospi.gov.in"}
SVG_NAMESPACE = b"http://www.w3.org/2000/svg"
LIBRARY_URLS = {s.encode() for s in (
    # XML namespaces (React DOM)
    "http://www.w3.org/1998/Math/MathML",
    "http://www.w3.org/1999/xhtml",
    "http://www.w3.org/1999/xlink",
    "http://www.w3.org/2000/svg",
    "http://www.w3.org/XML/1998/namespace",
    # error-help links (React, Next.js, Redux, Immer)
    "https://react.dev/errors/",
    "https://nextjs.org/docs/app/api-reference/functions/use-search-params#updating-searchparams",
    "https://nextjs.org/docs/messages/404-get-initial-props",
    "https://nextjs.org/docs/messages/failed-to-find-server-action",
    "https://nextjs.org/docs/messages/gssp-component-member",
    "https://nextjs.org/docs/messages/gssp-export",
    "https://nextjs.org/docs/messages/instant-link-prefetch-partial",
    "https://nextjs.org/docs/messages/instant-unrendered-segment",
    "https://nextjs.org/docs/messages/non-standard-node-env",
    "https://nextjs.org/docs/messages/public-next-folder-conflict",
    "https://nextjs.org/docs/messages/ssg-fallback-true-export",
    "https://bit.ly/3cXEKWf",
    # the URL polyfill (core-js): licence link and test strings
    "https://github.com/zloirock/core-js",
    "https://github.com/zloirock/core-js/blob/v3.38.1/LICENSE",
    "http://n",
    "https://a",
    "https://a#б",
    "https://a/c%20d?a=1&c=3",
    "https://a@b",
    "https://x",
    "https://тест",
)}
# Redux error links are template strings; the variable name is the minifier's.
REDUX_ERRORS = re.compile(rb"^https://redux(-toolkit)?\.js\.org/Errors\?code=\$\{[A-Za-z_$][\w$]*\}$")
FORBIDDEN = [b"googleapis", b"gstatic", b"127.0.0.1", b"NEXT_PUBLIC_"]
HOME_PATH = re.compile(rb"/(Users|home)/")
MARKERS = [b"C2PA", b"JUMBF", b"Exif", b"XMP"]
CSP_FIRST = b'<head><meta http-equiv="Content-Security-Policy" '


def url_allowed(url, rel, in_static):
    if OWN_LINK.match(url) or url in SOURCE_LINKS:
        return True
    if rel.suffix == ".svg" and url == SVG_NAMESPACE:
        return True
    return in_static and (url in LIBRARY_URLS or bool(REDUX_ERRORS.match(url)))


def problems(root):
    root = Path(root)
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root)
        in_static = rel.parts[:2] == ("_next", "static")
        data = path.read_bytes()
        if path.suffix == ".map":
            yield rel, "source map file"
        if path.suffix == ".html" and CSP_FIRST not in data:
            yield rel, "Content-Security-Policy is not the first tag in <head>"
        for word in FORBIDDEN:
            if word in data:
                yield rel, f"contains {word.decode()}"
        if HOME_PATH.search(data):
            yield rel, "contains a home-folder path"
        if b"localhost" in data and not in_static:
            yield rel, "contains localhost outside _next/static/"
        for marker in MARKERS:
            if marker in data:
                yield rel, f"contains {marker.decode()}"
        if any(not url_allowed(u, rel, in_static) for u in set(URL.findall(data))):
            yield rel, "URL not on the allow-list"


def main(root):
    found = list(problems(root))
    for rel, rule in found:
        print(f"{rel}: {rule}")
    count = sum(1 for p in Path(root).rglob("*") if p.is_file())
    print(f"static-site check: {count} files, {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "frontend/out"))
