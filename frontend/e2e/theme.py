"""Theme on the static site: light by default, dark only when chosen, and the choice is kept."""

from common import run


def visible_toggle(page):
    return page.locator("button[aria-label^='Switch to']:visible").first


def test_fresh_visit_in_a_dark_browser_opens_light(browser, base):
    ctx = browser.new_context(color_scheme="dark", viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.goto(base + "/", wait_until="networkidle")
    assert not page.evaluate("() => document.documentElement.classList.contains('dark')")
    assert page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
    ctx.close()


def test_choosing_dark_survives_a_reload(browser, base):
    for width in (1440, 390):
        ctx = browser.new_context(color_scheme="light", viewport={"width": width, "height": 900})
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        visible_toggle(page).click()
        assert page.evaluate("() => document.documentElement.classList.contains('dark')")
        page.reload(wait_until="networkidle")
        assert page.evaluate("() => document.documentElement.classList.contains('dark')")
        assert page.evaluate("() => localStorage.getItem('airix-theme')") == "dark"
        ctx.close()


if __name__ == "__main__":
    run([test_fresh_visit_in_a_dark_browser_opens_light, test_choosing_dark_survives_a_reload])
