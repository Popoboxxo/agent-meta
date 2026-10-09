"""Dialog semantics, focus management and live-region announcements (W2-D2).

Covers SR-D-10 / A2, SR-D-16 / A8 and SR-D-23 / A15 of
docs/plans/2026-10-07-bugfix-batch-2.md:

* the shared modal and the token prompt are *real* modal dialogs (role, name,
  ``aria-modal``), move focus into the dialog on open, trap Tab while open,
  close on Escape and return focus to the invoking element;
* toasts are announced through live regions, with errors assertive
  (``role="alert"``) and never auto-removed;
* the token prompt wires its error text to the input via ``aria-describedby``.

Focus behaviour is the subject of the first two tests, so they drive the UI
with real key presses and assert ``document.activeElement`` -- never a
synthetic click where the keyboard path is what is being verified.
"""

import json

import pytest
pytest.importorskip('playwright')
from playwright.sync_api import expect

IS_FOCUSED = "el => el === document.activeElement"
# True when the focused element is the dialog itself or lives inside it.
INSIDE = "el => !!document.activeElement && el.contains(document.activeElement)"
# Number every focusable element inside the modal, so each Tab press can be
# reported as an index -- and an index of `null` proves focus left the dialog.
MARK_CYCLE = (
    "() => { const nodes = Array.from(document.querySelectorAll("
    " '#modal-overlay button, #modal-overlay input, #modal-overlay select,"
    " #modal-overlay textarea, #modal-overlay a[href]'))"
    " .filter(n => !n.disabled && n.tabIndex >= 0);"
    " nodes.forEach((n, i) => { n.dataset.tabProbe = String(i); });"
    " return nodes.length; }"
)
FOCUSED_INDEX = (
    "() => { const a = document.activeElement;"
    " return a && a.dataset && a.dataset.tabProbe !== undefined ? Number(a.dataset.tabProbe) : null; }"
)
ACTIVE_DESC = "() => { const a = document.activeElement; return a ? (a.id || a.tagName) : null; }"


def _open_env_page(ctx, base):
    """Open Project -> Environments with one injected row (no repo writes)."""
    page = ctx.new_page()

    def inject_env(route):
        # Read-only fixture: inject one variable into the GET response so the
        # table renders a row without touching the repo's project.yaml.
        resp = route.fetch()
        data = resp.json()
        data["environments"] = {"KBD_TEST_VAR": {"description": "kbd", "default": "x"}}
        route.fulfill(response=resp, body=json.dumps(data))

    page.route("**/api/config/project", inject_env)
    page.goto(f"{base}/#/project/environments")
    page.wait_for_load_state("networkidle")
    return page


def _env_edit_button(page):
    """The per-row edit button -- the keyboard path into the env modal."""
    btn = page.locator("table.data tbody tr").first.locator("td").first.locator("button")
    expect(btn).to_be_visible(timeout=5000)
    return btn


def _assert_named_dialog(dialog, name):
    """The rendered accessibility tree exposes a *dialog* named `name`."""
    snapshot = dialog.aria_snapshot()
    assert f'dialog "{name}"' in snapshot.splitlines()[0], (
        f"expected a dialog named {name!r}, got: {snapshot.splitlines()[0]}"
    )


def test_env_modal_is_a_modal_dialog_with_trapped_focus(browser_ctx):
    """AC 1 + AC 2: opening the env modal by keyboard yields a labelled modal
    dialog that owns focus, traps Tab, closes on Escape and hands focus back
    to the env edit button."""
    ctx, base = browser_ctx
    page = _open_env_page(ctx, base)
    try:
        btn = _env_edit_button(page)

        # Open by keyboard -- the exact path the D-09 review exercised.
        btn.focus()
        assert btn.evaluate(IS_FOCUSED)
        page.keyboard.press("Enter")

        dialog = page.locator("#modal-overlay")
        expect(dialog).to_be_visible(timeout=5000)

        # AC 1: a real dialog, not a styled div.
        assert dialog.evaluate("el => el.tagName") == "DIALOG"
        expect(dialog).to_have_attribute("role", "dialog")
        expect(dialog).to_have_attribute("aria-modal", "true")
        assert dialog.get_attribute("aria-labelledby") == "modal-title"
        expect(dialog).to_contain_text("Edit: KBD_TEST_VAR")
        _assert_named_dialog(dialog, "Edit: KBD_TEST_VAR")

        # AC 2a: focus moved into the dialog, off the invoking button.
        assert dialog.evaluate(INSIDE), (
            f"focus stayed outside the dialog on {page.evaluate(ACTIVE_DESC)}"
        )
        assert not btn.evaluate(IS_FOCUSED)

        # AC 2b: Tab cycles inside the dialog and never escapes to the page
        # behind the overlay (the review found the first Tab landing there).
        focusables = page.evaluate(MARK_CYCLE)
        assert focusables >= 4, f"expected a real focus cycle, found {focusables} elements"
        seen = []
        for _ in range(focusables + 4):
            page.keyboard.press("Tab")
            index = page.evaluate(FOCUSED_INDEX)
            assert index is not None, f"Tab escaped the dialog to {page.evaluate(ACTIVE_DESC)}"
            seen.append(index)
        assert sorted(set(seen)) == list(range(focusables)), (
            f"Tab did not visit every dialog element exactly once: {seen}"
        )

        # AC 2c/2d: Escape closes, focus returns to the invoking button.
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        assert btn.evaluate(IS_FOCUSED), "focus must return to the env edit button"
    finally:
        page.close()


def test_token_prompt_is_a_dialog_with_described_error(browser_ctx):
    """AC 1 + AC 4: the token prompt is a labelled modal dialog whose error
    text is the input's aria-describedby target."""
    ctx, base = browser_ctx
    page = ctx.new_page()
    calls = {"n": 0}

    def auth_gate(route):
        # Answer the very first project-config call with 401 so the UI has to
        # open its token prompt; let everything after it through untouched.
        calls["n"] += 1
        if calls["n"] == 1:
            route.fulfill(
                status=401,
                content_type="application/json",
                body=json.dumps({"error": "unauthorized"}),
            )
            return
        route.continue_()

    page.route("**/api/config/project", auth_gate)
    try:
        page.goto(f"{base}/#/project/environments")
        page.wait_for_load_state("networkidle")

        dialog = page.locator("dialog.token-prompt-overlay")
        expect(dialog).to_be_visible(timeout=5000)

        # AC 1 for the token prompt.
        assert dialog.evaluate("el => el.tagName") == "DIALOG"
        expect(dialog).to_have_attribute("role", "dialog")
        expect(dialog).to_have_attribute("aria-modal", "true")
        assert dialog.get_attribute("aria-labelledby") == "token-prompt-title"
        _assert_named_dialog(dialog, "Admin token required")

        # Focus starts in the dialog, on the token input.
        token_input = dialog.locator("#token-prompt-input")
        assert token_input.evaluate(IS_FOCUSED)
        assert dialog.evaluate(INSIDE)

        # AC 4a: the input points at the error element that is rendered.
        assert token_input.get_attribute("aria-describedby") == "token-prompt-error"

        # An empty submit surfaces the error ...
        dialog.get_by_role("button", name="Continue").click()
        error_el = dialog.locator("#token-prompt-error")
        expect(error_el).to_have_text("Enter a token.")

        # ... and the referenced id resolves to *that* element, inside this
        # dialog (AC 4b).
        resolves = dialog.evaluate(
            "el => { const input = el.querySelector('#token-prompt-input');"
            " const target = document.getElementById(input.getAttribute('aria-describedby'));"
            " return !!target && target.id === 'token-prompt-error' && el.contains(target)"
            " && (target.textContent || '').trim() !== ''; }"
        )
        assert resolves, "aria-describedby must resolve to the rendered error text"

        # Escape closes the dialog and takes it off the DOM again.
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(page.locator("dialog.token-prompt-overlay")).to_have_count(0)
    finally:
        page.close()


def test_toast_container_is_a_polite_status_region(browser_ctx):
    """AC 3a: non-error toasts are announced politely -- the container is a
    status live region and nothing announces assertively at rest."""
    ctx, base = browser_ctx
    page = ctx.new_page()
    try:
        page.goto(f"{base}/#/project/environments")
        page.wait_for_load_state("networkidle")

        container = page.locator("#toast-container")
        expect(container).to_have_attribute("role", "status")
        assert container.evaluate("el => el.getAttribute('role') !== 'alert'")
        assert page.locator("#toast-container [role='alert']").count() == 0
    finally:
        page.close()


def test_error_toast_is_assertive_and_never_auto_removed(browser_ctx):
    """AC 3b: an error toast announces assertively (role="alert") and survives
    the auto-dismiss window every other toast uses, until a later error
    replaces it."""
    ctx, base = browser_ctx
    page = _open_env_page(ctx, base)
    try:
        btn = _env_edit_button(page)
        btn.focus()
        page.keyboard.press("Enter")

        dialog = page.locator("#modal-overlay")
        expect(dialog).to_be_visible(timeout=5000)
        name_input = dialog.locator("#modal-body input").first
        expect(name_input).to_be_visible(timeout=5000)

        # Rejected before any network call: an empty variable name.
        name_input.fill("")
        dialog.get_by_role("button", name="Save", exact=True).click()

        error_toast = page.locator(".toast-error")
        expect(error_toast).to_be_visible(timeout=2000)
        expect(error_toast).to_have_text("Name is required")
        expect(error_toast).to_have_attribute("role", "alert")
        expect(dialog).to_be_visible(), "a rejected save must keep the modal open"

        # Well past the 3500 ms (+ fade) every non-error toast uses.
        page.wait_for_timeout(4200)
        expect(error_toast).to_be_visible()
        expect(error_toast).to_have_text("Name is required")

        # Persistent until replaced -- not stacked up forever.
        dialog.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator(".toast-error")).to_have_count(1)
        expect(error_toast).to_have_text("Name is required")

        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
    finally:
        page.close()
