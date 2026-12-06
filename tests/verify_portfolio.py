import argparse
import functools
import http.server
import pathlib
import socketserver
import sys
import threading
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server():
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def run_smoke(page, base_url):
    resp = page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
    assert resp is not None and resp.status == 200, f"Expected HTTP 200, got {resp.status if resp else None}"

    assert page.locator('meta[name="color-scheme"]').get_attribute("content") in ("dark", "light", "dark light")
    assert page.locator('meta[property="og:title"]').get_attribute("content"), "Missing og:title"
    assert page.locator('meta[property="og:description"]').get_attribute("content"), "Missing og:description"
    assert page.locator('meta[property="og:type"]').get_attribute("content") == "website"

    assert page.locator("h1").count() == 1, f"Expected single h1, got {page.locator('h1').count()}"
    assert page.locator("header").count() >= 1
    assert page.locator("nav").count() >= 1
    assert page.locator("main").count() == 1
    assert page.locator("footer").count() == 1
    assert page.locator("a.skip-link").count() == 1

    for sec in ("hero", "about", "skills", "projects", "education", "contacts"):
        assert page.locator(f"#{sec}").count() == 1, f"Missing section #{sec}"

    dialog = page.locator("dialog#project-dialog")
    assert dialog.count() == 1, "Missing dialog#project-dialog"
    assert dialog.get_attribute("closedby") == "any", "Missing closedby='any'"
    assert dialog.get_attribute("role") is None, "Native dialog must not have role='dialog'"
    assert dialog.get_attribute("aria-modal") is None, "Native dialog must not have aria-modal"
    assert page.locator('a[href="assets/resume.pdf"][download]').count() == 1
    print("PASS: smoke")


def run_layout(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
    for width, height in ((1280, 800), (820, 1024), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, f"Horizontal overflow detected at {width}x{height}"

        bottom_nav_display = page.locator(".bottom-nav").evaluate("el => getComputedStyle(el).display")
        site_nav_display = page.locator(".site-nav").evaluate("el => getComputedStyle(el).display")
        if width < 768:
            assert bottom_nav_display != "none", "Bottom nav must be visible below 768px"
            assert site_nav_display == "none", "Desktop nav must hide below 768px"
            btn_heights = page.locator(
                ".hero-actions .btn, .bottom-nav-link, .ide-tab, #ide-run-btn, #theme-toggle, .filter-btn, .project-actions .btn, .copy-btn, button.skill-tag"
            ).evaluate_all(
                "els => els.map(el => ({cls: el.className || el.id, h: el.getBoundingClientRect().height}))"
            )
            too_small = [b for b in btn_heights if b["h"] < 48]
            assert not too_small, f"Mobile tap targets < 48px: {too_small}"
            dot_box = page.locator(".status-dot").bounding_box()
            text_box = page.locator(".status-badge span:nth-child(2)").bounding_box()
            assert dot_box and text_box and dot_box["y"] >= text_box["y"] and dot_box["y"] < text_box["y"] + text_box["height"], (
                f"Status dot wrapped away from text: dot={dot_box}, text={text_box}"
            )
            footer_bottom = page.locator(".site-footer").evaluate("el => parseFloat(getComputedStyle(el).paddingBottom)")
            assert footer_bottom >= 80, f"Footer padding-bottom too small for bottom nav: {footer_bottom}"
        else:
            assert bottom_nav_display == "none", f"Bottom nav must be hidden at {width}px"
            assert site_nav_display != "none", f"Desktop nav must be visible at {width}px"

        body_bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        assert body_bg == "rgb(11, 17, 32)", f"Expected dark default #0B1120, got {body_bg}"
    ctx.close()

    # Check reduced-motion keeps all reveal sections visible and light theme styles work
    ctx_rm = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
    page_rm = ctx_rm.new_page()
    page_rm.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
    opacities = page_rm.locator("[data-reveal]").evaluate_all("els => els.map(el => getComputedStyle(el).opacity)")
    assert all(o == "1" for o in opacities), f"Reduced-motion left sections hidden: {opacities}"

    page_rm.evaluate("""() => {
      document.querySelector('meta[name="color-scheme"]').setAttribute('content', 'light');
      document.documentElement.dataset.theme = 'light';
    }""")
    page_rm.wait_for_timeout(320)
    light_bg = page_rm.evaluate("getComputedStyle(document.body).backgroundColor")
    ide_bg = page_rm.locator(".ide-window").evaluate("el => getComputedStyle(el).backgroundColor")
    assert light_bg == "rgb(248, 250, 252)", f"Expected light bg #F8FAFC, got {light_bg}"
    assert ide_bg != light_bg, "IDE code card should stay dark-contrasted in light theme"
    ctx_rm.close()
    print("PASS: layout")


def run_data(page, base_url):
    page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
    data = page.evaluate("() => window.NKPortfolioData")
    assert data is not None, "window.NKPortfolioData is missing"
    assert set(data["IDE_TABS"].keys()) == {"developer", "skills", "contacts"}
    assert len(data["DOTNET_RUN_LINES"]) >= 4

    project_ids = [p["id"] for p in data["PROJECTS"]]
    assert project_ids == ["programing-labs", "matrix", "console-text-editor", "oop-c-sharp"]

    skill_buttons = page.locator("button.skill-tag[data-skill]").evaluate_all(
        "els => els.map(el => el.dataset.skill)"
    )
    assert set(skill_buttons) == set(data["SKILL_PROJECT_MAP"].keys()), (
        f"Mismatch between HTML skill buttons and SKILL_PROJECT_MAP: {set(skill_buttons) ^ set(data['SKILL_PROJECT_MAP'].keys())}"
    )
    for mapped in data["SKILL_PROJECT_MAP"].values():
        assert set(mapped).issubset(set(project_ids))

    serialized = page.evaluate("() => JSON.stringify(window.NKPortfolioData)")
    body_text = page.locator("body").inner_text()
    for banned in ("Singleton", "SLAE", "СЛАУ", "PyBionic", "space-invaders", "ShelfLife"):
        assert banned.lower() not in serialized.lower(), f"Banned claim '{banned}' found in NKPortfolioData"
        assert banned.lower() not in body_text.lower(), f"Banned claim '{banned}' found in body text"
    print("PASS: data")


def run_interactive(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

    page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")

    # 1. Theme toggle + color-scheme sync + persistence across reload
    toggle = page.locator("#theme-toggle")
    assert toggle.get_attribute("aria-pressed") == "false"
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark", "Default color-scheme must be dark"
    toggle.click()
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    assert page.locator('meta[name="color-scheme"]').get_attribute("content") == "light"
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light", "Light toggle must update CSS color-scheme"
    assert toggle.get_attribute("aria-pressed") == "true"
    page.reload(wait_until="domcontentloaded")
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
    page.locator("#theme-toggle").click()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"

    # 2. Hero IDE tabs + keyboard navigation + dotnet run
    page.locator('#tab-skills').click()
    assert "Where" in page.locator("#ide-code").inner_text()
    page.locator("#tab-skills").press("ArrowRight")
    assert page.locator("#tab-contacts").get_attribute("aria-selected") == "true"
    assert "nasibullo2003" in page.locator("#ide-code").inner_text()

    page.locator("#ide-run-btn").click()
    page.locator("#ide-console").wait_for(state="visible", timeout=4000)
    page.wait_for_function(
        "() => document.querySelector('#ide-console').innerText.includes('Готов к работе в офисе')",
        timeout=5000,
    )

    # 3. Project filters (document.startViewTransition updates DOM asynchronously on next frame)
    assert page.locator("#projects-grid .project-card").count() == 4
    page.locator('.filter-btn[data-filter="gui"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card').length === 2", timeout=3000)
    page.locator('.filter-btn[data-filter="console"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card').length === 2 && document.querySelector('#projects-grid').innerText.includes('console-text-editor') || document.querySelector('#projects-grid').innerText.includes('Консольный текстовый редактор')", timeout=3000)
    page.locator('.filter-btn[data-filter="oop"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card').length === 3", timeout=3000)
    page.locator('.filter-btn[data-filter="all"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card').length === 4", timeout=3000)

    # 4. Skill cross-filter + aria-pressed + symmetric category filter collision
    skill_inh = page.locator('button.skill-tag[data-skill="Наследование"]')
    assert skill_inh.get_attribute("aria-pressed") == "false"
    page.locator('.filter-btn[data-filter="console"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card').length === 2", timeout=3000)
    skill_inh.click()
    assert skill_inh.get_attribute("aria-pressed") == "true"
    page.locator("#skill-filter-banner").wait_for(state="visible", timeout=3000)
    # Cross-category skill ("Наследование" -> matrix + oop-c-sharp) must reset filter to "all" so both show
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card.is-highlighted').length === 2", timeout=3000)
    # Reverse collision: selecting an incompatible category filter ("gui" vs active "virtual / override") clears activeSkill
    page.locator('button.skill-tag[data-skill="virtual / override"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card.is-highlighted').length === 1", timeout=3000)
    page.locator('.filter-btn[data-filter="gui"]').click()
    page.locator("#skill-filter-banner").wait_for(state="hidden", timeout=3000)
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card.is-highlighted').length === 0", timeout=3000)
    page.locator('.filter-btn[data-filter="all"]').click()
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card').length === 4", timeout=3000)
    page.locator('button.skill-tag[data-skill="Windows Forms"]').click()
    page.locator("#skill-filter-banner").wait_for(state="visible", timeout=3000)
    page.locator("#reset-skill-filter").click()
    page.locator("#skill-filter-banner").wait_for(state="hidden", timeout=3000)
    assert page.locator('button.skill-tag[data-skill="Windows Forms"]').get_attribute("aria-pressed") == "false"
    page.wait_for_function("() => document.querySelectorAll('#projects-grid .project-card.is-highlighted').length === 0", timeout=3000)

    # 5. Native <dialog> open, close button, Esc, backdrop outside click, and offline GIF graceful fallback
    dialog = page.locator("dialog#project-dialog")
    page.locator('#projects-grid .project-card[data-project-id="matrix"] .open-dialog-btn').click()
    assert dialog.evaluate("el => el.open === true")
    assert "SquareMatrix" in page.locator("#dialog-body").inner_text()
    # Close via close button
    page.locator("#dialog-close-btn").click()
    page.wait_for_function("() => !document.querySelector('#project-dialog').open", timeout=3000)
    assert dialog.get_attribute("data-closing") is None

    # Re-open and close via Esc
    page.locator('#projects-grid .project-card[data-project-id="programing-labs"] .open-dialog-btn').click()
    assert dialog.evaluate("el => el.open === true")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.querySelector('#project-dialog').open", timeout=3000)

    # Re-open and test blocked external GIF offline grace + backdrop click close
    assert not errors, f"Unexpected console/page errors before offline test: {errors}"
    page.route("https://raw.githubusercontent.com/**", lambda route: route.abort())
    page.locator('#projects-grid .project-card[data-project-id="matrix"] .open-dialog-btn').click()
    gif_btn = page.locator("#dialog-load-gif-btn")
    assert gif_btn.count() == 1
    gif_btn.click()
    page.wait_for_function(
        "() => document.querySelector('#dialog-gif-status')?.innerText.includes('Не удалось загрузить')",
        timeout=4000,
    )
    box = dialog.bounding_box()
    assert box is not None
    page.mouse.click(5, 5)
    page.wait_for_function("() => !document.querySelector('#project-dialog').open", timeout=3000)
    page.unroute("https://raw.githubusercontent.com/**")
    errors = [e for e in errors if "ERR_FAILED" not in e]

    # 6. Copy button toast
    page.locator('.copy-btn[data-copy="nasibullo.khalilov@bk.ru"]').click()
    page.wait_for_function(
        "() => document.querySelector('#toast').classList.contains('is-visible') && document.querySelector('#toast').innerText.includes('Email скопирован!')",
        timeout=3000,
    )

    assert not errors, f"Console/page errors detected: {errors}"
    ctx.close()

    # 7. Reduced motion instant dotnet run
    ctx_rm = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
    page_rm = ctx_rm.new_page()
    page_rm.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
    page_rm.locator("#ide-run-btn").click()
    assert "Готов к работе в офисе" in page_rm.locator("#ide-console").inner_text()
    ctx_rm.close()
    print("PASS: interactive")


def run_e2e_and_a11y(browser, base_url):
    # 1. Local asset HTTP status & accessibility audit
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    local_failures = []

    def on_response(resp):
        if resp.url.startswith(base_url) and resp.status >= 400:
            local_failures.append(f"{resp.status} {resp.url}")

    page.on("response", on_response)
    page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")

    # Fetch resume PDF directly via HTTP to confirm downloadable target
    pdf_status = page.evaluate("() => fetch('assets/resume.pdf').then(r => r.status)")
    assert pdf_status == 200, f"Expected assets/resume.pdf HTTP 200, got {pdf_status}"
    assert not local_failures, f"Local asset failures: {local_failures}"

    assert page.locator("html").get_attribute("lang") == "ru"
    # Decorative SVGs must have aria-hidden="true" unless role="img"
    bad_svgs = page.evaluate(
        "() => [...document.querySelectorAll('svg')].filter(s => s.getAttribute('role') !== 'img' && s.getAttribute('aria-hidden') !== 'true').length"
    )
    assert bad_svgs == 0, f"Found {bad_svgs} SVGs missing aria-hidden='true' or role='img'"

    missing_alt = page.evaluate(
        "() => [...document.querySelectorAll('img')].filter(i => i.getAttribute('alt') === null).length"
    )
    assert missing_alt == 0, f"Found {missing_alt} <img> tags missing alt attribute"
    ctx.close()

    # 2. Direct file:// opening test (verifies zero CORS/ES-module errors)
    file_url = (ROOT / "index.html").resolve().as_uri()
    ctx_file = browser.new_context(viewport={"width": 1280, "height": 800})
    page_file = ctx_file.new_page()
    file_errors = []
    page_file.on("pageerror", lambda e: file_errors.append(str(e)))
    page_file.on("console", lambda msg: file_errors.append(msg.text) if msg.type == "error" and "ERR_" not in msg.text else None)

    page_file.goto(file_url, wait_until="domcontentloaded")
    assert page_file.locator("#projects-grid .project-card").count() == 4, "file:// did not render 4 projects"
    page_file.locator("#theme-toggle").click()
    assert page_file.evaluate("document.documentElement.dataset.theme") == "light"
    page_file.locator('#projects-grid .project-card[data-project-id="oop-c-sharp"] .open-dialog-btn').click()
    assert page_file.locator("#project-dialog").evaluate("el => el.open === true")
    page_file.locator("#dialog-close-btn").click()
    page_file.wait_for_function("() => !document.querySelector('#project-dialog').open", timeout=3000)
    assert not file_errors, f"file:// mode errors: {file_errors}"
    ctx_file.close()
    print("PASS: e2e_and_a11y")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--layout", action="store_true")
    parser.add_argument("--data", action="store_true")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()

    httpd, port = start_server()
    base_url = f"http://127.0.0.1:{port}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()
            if args.smoke or args.all:
                run_smoke(page, base_url)
            if args.data or args.all:
                run_data(page, base_url)
            context.close()
            if args.layout or args.all:
                run_layout(browser, base_url)
            if args.interactive or args.all:
                run_interactive(browser, base_url)
            if args.all:
                run_e2e_and_a11y(browser, base_url)
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    main()
