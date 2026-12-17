"""
place_csp_first.py
Moves the Content-Security-Policy meta tag to the start of <head> in every
HTML file of the static GitHub Pages build. Next.js writes its own charset,
viewport, preload and script tags first, and a meta policy covers only what
comes after it.

    python3 scripts/place_csp_first.py frontend/out
"""

import re
import sys
from pathlib import Path

CSP_TAG = re.compile(r'<meta http-equiv="Content-Security-Policy" content="[^"]*"/>')


def place(html):
    tags = CSP_TAG.findall(html)
    if len(tags) != 1:
        raise ValueError(f"expected one Content-Security-Policy meta tag, found {len(tags)}")
    html = html.replace(tags[0], "", 1)
    head = html.index("<head>") + len("<head>")
    return html[:head] + tags[0] + html[head:]


def main(root):
    files = sorted(Path(root).rglob("*.html"))
    for path in files:
        path.write_text(place(path.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"place-csp: policy first in {len(files)} HTML file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "frontend/out"))
