"""Optional Chromium end-to-end checks for the shipped static assets and Studio."""

import json
import os
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from expertbr.publish import export_site


@pytest.fixture(scope="module")
def browser():
    executable = os.environ.get("EXPERTBR_BROWSER")
    if not executable:
        pytest.skip("Set EXPERTBR_BROWSER to a Chromium executable or managed")
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as runtime:
        instance = runtime.chromium.launch(executable_path=None if executable == "managed" else executable, headless=True)
        try:
            yield instance
        finally:
            instance.close()


def screenshot(page, name):
    destination = os.environ.get("EXPERTBR_SCREENSHOTS")
    if destination:
        target = Path(destination)
        target.mkdir(parents=True, exist_ok=True)
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=target / (name + ".png"), full_page=True, animations="disabled")


def test_static_site(browser, tmp_path):
    export_site(tmp_path)

    def files(*args, **kwargs):
        return SimpleHTTPRequestHandler(*args, directory=tmp_path, **kwargs)

    with ThreadingHTTPServer(("127.0.0.1", 0), files) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        address = f"http://127.0.0.1:{server.server_port}/"
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, reduced_motion="reduce", locale="en-US")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(address)
            page.locator("#hero-size").get_by_text("5.26").wait_for()
            page.locator("#data-badge").get_by_text("Illustrative demo").wait_for()
            page.locator("#chart circle").first.focus()
            assert "Jan" in page.locator("#chart-detail").inner_text()
            screenshot(page, "dashboard")
            page.get_by_role("link", name="Compare").click()
            page.locator("#compare-left").select_option(label="Atlas")
            page.locator("#compare-right").select_option(label="Signal")
            page.locator("#compare-result").get_by_text("-34,016 lines").wait_for()
            screenshot(page, "compare")
            page.get_by_role("link", name="Card Studio").click()
            page.locator("#card-preview[src^='blob:']").wait_for()
            page.locator("#card-type").select_option("ultimate")
            page.locator("#card-title").fill("Custom portfolio")
            page.locator("#preview-mode").select_option("light")
            page.locator("#readme-preview.light").wait_for()
            page.get_by_role("button", name="Move down: Featured size").click()
            page.locator("#card-sections .sortable").first.get_by_text("Metrics").wait_for()
            with page.expect_download() as downloaded:
                page.get_by_role("button", name="PNG", exact=True).click()
            assert Path(downloaded.value.path()).read_bytes().startswith(b"\x89PNG")
            screenshot(page, "card-studio")
            page.get_by_role("link", name="Color Studio").first.click()
            page.locator("#theme").select_option("github-light")
            page.locator("#color-gradient").fill("#ffffff | hsl(224, 55%, 92%)")
            page.locator("#color-preview[src^='blob:']").wait_for()
            screenshot(page, "color-studio")
            page.get_by_role("link", name="ExpertSI & docs").click()
            page.locator("#calc-result").get_by_text("1.000 Br").wait_for()
            page.locator("#calc-from").select_option("Br")
            page.locator("#calc-to").select_option("lines")
            page.locator("#calc-value").fill("2")
            page.locator("#calc-result").get_by_text("180,000.000 lines").wait_for()
            screenshot(page, "expertsi")
            page.get_by_role("link", name="Set up ExpertBr").click()
            page.locator("#setup-card").select_option("projects")
            with page.expect_download() as downloaded:
                page.get_by_role("button", name="Download config").click()
            config = json.loads(Path(downloaded.value.path()).read_text(encoding="utf-8"))
            assert config["profile_card"] == "projects" and config["projects"] == []
            screenshot(page, "setup")
            page.get_by_role("link", name="ExpertSI & docs").click()
            page.locator("#locale").select_option("ru")
            page.get_by_role("heading", name="Стандарт ExpertSI").wait_for()
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(address + "#dashboard")
            page.locator("#chart svg").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
            assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--motion').trim()") == "0s"
            screenshot(page, "dashboard-mobile")
            assert not errors
        finally:
            page.close()
            server.shutdown()
            thread.join()


def test_local_studio(browser, tmp_path):
    sample = tmp_path / "confidential-code"
    sample.mkdir()
    (sample / "alpha.py").write_text("# Internal\nprint(7)\n", encoding="utf-8")
    config = tmp_path / "private.json"
    worker = subprocess.Popen([sys.executable, "-m", "expertbr.cli", "studio", "--config",
                               str(config), "--port", "0", "--no-browser"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    page = browser.new_page(viewport={"width": 1440, "height": 985}, locale="en-US")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        address = worker.stdout.readline().strip().split()[-1]
        with pytest.raises(HTTPError, match="403"):
            urlopen(address + "api/state")
        with pytest.raises(HTTPError, match="403"):
            urlopen(Request(address, headers={"Host": "invalid.example"}))
        page.goto(address)
        page.get_by_role("button", name="Add project").click()
        page.locator("#project-name").fill("Private codebase")
        page.locator("#source-kind").select_option("local")
        page.locator("#source-location").fill(str(sample))
        page.locator("#project-working").check()
        page.locator("#project-mode").select_option("alias")
        page.locator("#project-alias").fill("Published alias")
        page.get_by_role("button", name="Save project").click()
        page.get_by_role("button", name="Scan projects").click()
        page.get_by_text("Measurements updated.").wait_for(timeout=15000)
        page.get_by_role("button", name="Review public data").click()
        page.locator("#public-preview").get_by_text("Published alias", exact=False).wait_for()
        public = json.loads(page.locator("#public-preview").inner_text())
        assert public["projects"] == [{"name": "Published alias", "lines": 2, "br": 2 / 90000}]
        assert "confidential-code" not in repr(public)
        page.get_by_role("button", name="Approve and export locally").click()
        page.get_by_text("Public files exported", exact=False).wait_for()
        assert (tmp_path / ".expertbr" / "public" / "ultimate.svg").is_file()
        screenshot(page, "studio-projects")
        page.get_by_role("link", name="Card Studio").click()
        page.locator("#card-preview[src^='blob:']").wait_for()
        with page.expect_download() as downloaded:
            page.get_by_role("button", name="SVG", exact=True).first.click()
        assert "Published alias" in Path(downloaded.value.path()).read_text(encoding="utf-8")
        assert "Private codebase" not in Path(downloaded.value.path()).read_text(encoding="utf-8")
        assert not errors
    finally:
        page.close()
        worker.terminate()
        worker.wait(timeout=10)
