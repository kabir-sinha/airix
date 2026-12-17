"""
Every page of the static site, light and dark, at 1440 and 390 px wide:
no request to another site, no console error, no sideways overflow. At
390 px the headline table on the Overview fits without scrolling.
"""

from urllib.parse import urlparse

from common import PAGES, run


def sweep(browser, base, theme, width):
    origin = urlparse(base).netloc
    ctx = browser.new_context(viewport={"width": width, "height": 900}, color_scheme=theme)
    if theme == "dark":
        ctx.add_init_script("localStorage.setItem('airix-theme', 'dark')")
    page = ctx.new_page()
    offsite, errors = [], []
    page.on("request", lambda r: urlparse(r.url).netloc not in (origin, "") and offsite.append(r.url))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    problems = []
    for path in PAGES:
        offsite.clear()
        errors.clear()
        page.goto(base + path, wait_until="networkidle")
        page.wait_for_timeout(400)
        dark = page.evaluate("() => document.documentElement.classList.contains('dark')")
        overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        if path == "/404.html":
            errors[:] = [e for e in errors if "404" not in e]  # the page itself is served with status 404 on GitHub Pages
        if offsite:
            problems.append(f"{path}: {len(offsite)} request(s) to other sites")
        if errors:
            problems.append(f"{path}: console error(s): {errors[:2]}")
        if overflow > 0:
            problems.append(f"{path}: {overflow} px of sideways overflow")
        if dark != (theme == "dark"):
            problems.append(f"{path}: wrong theme")
        if path == "/" and width == 390:
            scroll = page.evaluate("() => { const c = document.querySelector('.band .overflow-x-auto'); return c.scrollWidth - c.clientWidth; }")
            if scroll > 0:
                problems.append(f"/: headline table scrolls by {scroll} px at 390 px")
    ctx.close()
    assert not problems, "\n".join(problems)


def test_light_1440(browser, base):
    sweep(browser, base, "light", 1440)


def test_light_390(browser, base):
    sweep(browser, base, "light", 390)


def test_dark_1440(browser, base):
    sweep(browser, base, "dark", 1440)


def test_dark_390(browser, base):
    sweep(browser, base, "dark", 390)


if __name__ == "__main__":
    run([test_light_1440, test_light_390, test_dark_1440, test_dark_390])
