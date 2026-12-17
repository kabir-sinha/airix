"""Info box behaviour on the static site: timings, pinning and every way it closes."""

from common import run

OPEN = ".popover"


def page_at(browser, base, path="/", width=1440, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    page = ctx.new_page()
    page.goto(base + path, wait_until="networkidle")
    page.wait_for_selector(".info-btn")
    page.mouse.move(2, height - 2)  # start well away from every button
    return page


def centre(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def first_button(page):
    btn = page.locator(".info-btn").first
    btn.scroll_into_view_if_needed()
    return btn


def is_open(page):
    return page.locator(OPEN).count() == 1


def test_resting_300_ms_stays_closed(browser, base):
    page = page_at(browser, base)
    page.mouse.move(*centre(first_button(page)))
    page.wait_for_timeout(300)
    assert not is_open(page)


def test_resting_750_ms_opens(browser, base):
    page = page_at(browser, base)
    btn = first_button(page)
    page.mouse.move(*centre(btn))
    page.wait_for_timeout(750)
    assert is_open(page)
    assert btn.get_attribute("aria-expanded") == "true"
    assert btn.get_attribute("aria-controls") == page.locator(OPEN).get_attribute("id")


def test_quick_pass_over_stays_closed(browser, base):
    page = page_at(browser, base)
    x, y = centre(first_button(page))
    page.mouse.move(x - 40, y)
    page.mouse.move(x + 40, y, steps=5)
    page.wait_for_timeout(900)
    assert not is_open(page)


def test_moving_into_the_box_keeps_it_open(browser, base):
    page = page_at(browser, base)
    x, y = centre(first_button(page))
    page.mouse.move(x, y)
    page.wait_for_timeout(750)
    pop = page.locator(OPEN).bounding_box()
    page.mouse.move(pop["x"] + 20, pop["y"] + pop["height"] / 2, steps=12)
    page.wait_for_timeout(700)
    assert is_open(page)


def test_leaving_closes_within_400_ms(browser, base):
    page = page_at(browser, base)
    x, y = centre(first_button(page))
    page.mouse.move(x, y)
    page.wait_for_timeout(750)
    assert is_open(page)
    page.mouse.move(x, y - 200)
    page.wait_for_timeout(400)
    assert not is_open(page)


def test_click_pins_it(browser, base):
    page = page_at(browser, base)
    btn = first_button(page)
    btn.click()
    x, y = centre(btn)
    page.mouse.move(x, y - 200)
    page.wait_for_timeout(900)
    assert is_open(page)
    btn.click()
    assert not is_open(page)


def test_escape_closes_and_does_not_reopen_while_resting(browser, base):
    page = page_at(browser, base)
    btn = first_button(page)
    btn.click()
    assert is_open(page)
    page.keyboard.press("Escape")
    assert not is_open(page)
    assert page.evaluate("() => document.activeElement.classList.contains('info-btn')")
    page.wait_for_timeout(900)
    assert not is_open(page)


def test_click_outside_closes(browser, base):
    page = page_at(browser, base)
    btn = first_button(page)
    btn.click()
    assert is_open(page)
    page.mouse.click(5, 5)
    assert not is_open(page)


def test_tab_past_a_pinned_box_closes_it(browser, base):
    page = page_at(browser, base)
    btn = first_button(page)
    btn.focus()
    page.keyboard.press("Enter")
    assert is_open(page)
    page.keyboard.press("Tab")  # to the Glossary link inside the box
    assert is_open(page)
    page.keyboard.press("Tab")  # out of the box
    assert not is_open(page)


def test_only_one_box_is_open(browser, base):
    page = page_at(browser, base)
    buttons = page.locator(".info-btn")
    assert buttons.count() >= 2
    buttons.nth(0).click()
    buttons.nth(1).scroll_into_view_if_needed()
    buttons.nth(1).click()
    assert page.locator(OPEN).count() == 1


def test_a_box_in_a_scrolled_table_is_not_clipped(browser, base):
    page = page_at(browser, base, width=390, height=700)
    btn = page.locator(".overflow-x-auto .info-btn").first
    btn.scroll_into_view_if_needed()
    page.evaluate("() => window.scrollBy(0, 120)")
    btn.click()
    pop = page.locator(OPEN).bounding_box()
    assert pop["x"] >= 8 and pop["x"] + pop["width"] <= 390 - 8 + 0.5
    assert pop["y"] >= 0 and pop["y"] + pop["height"] <= 700
    # every corner of the box is the box itself, not something drawn over or clipping it
    for cx, cy in [(pop["x"] + 2, pop["y"] + 2), (pop["x"] + pop["width"] - 2, pop["y"] + pop["height"] - 2)]:
        assert page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('.popover')", [cx, cy])


if __name__ == "__main__":
    run([
        test_resting_300_ms_stays_closed,
        test_resting_750_ms_opens,
        test_quick_pass_over_stays_closed,
        test_moving_into_the_box_keeps_it_open,
        test_leaving_closes_within_400_ms,
        test_click_pins_it,
        test_escape_closes_and_does_not_reopen_while_resting,
        test_click_outside_closes,
        test_tab_past_a_pinned_box_closes_it,
        test_only_one_box_is_open,
        test_a_box_in_a_scrolled_table_is_not_clipped,
    ])
