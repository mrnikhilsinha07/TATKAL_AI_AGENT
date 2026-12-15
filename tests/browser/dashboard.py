"""Run with Playwright against a disposable local server and database."""

import os
import shutil
import sys
import socket
import tempfile
import threading
import time
from pathlib import Path
from contextlib import contextmanager

import uvicorn
from playwright.sync_api import sync_playwright, expect


@contextmanager
def test_server():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    with tempfile.TemporaryDirectory() as folder, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        os.environ["TATKAL_DB"] = os.path.join(folder, "demo.db")
        server = uvicorn.Server(uvicorn.Config("app.main:app", log_level="warning"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [listener]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("Test server unavailable")
            yield f"http://127.0.0.1:{listener.getsockname()[1]}/"
        finally:
            server.should_exit = True
            thread.join(5)


with test_server() as url, sync_playwright() as runtime:
    browser = runtime.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.set_default_timeout(5000)
    page.add_init_script("""
        window.calls=[];
        window.Notification=class {
            static permission='default';
            static async requestPermission(){return this.permission='granted'}
            constructor(title,{body}){window.calls.push(body)}
        };
    """)
    page.goto(url)
    loc = page.locator
    expect(loc("#wizard")).to_be_visible()
    expect(loc("#dbState")).to_have_text("Encrypted")
    for width in [320, 390, 1280]:
        page.set_viewport_size(dict(width=width, height=800))
        assert loc("#wizard").evaluate(
            "el => el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight"
        )
    page.click("#checkAgain")
    page.click("#setupNext")
    page.select_option("#setupModel", "rules")
    page.click("#setupNext")
    page.click("#setupBack")
    page.click("#setupNext")
    page.click("#setupNext")
    expect(loc("#model")).to_have_value("rules")
    page.click("#systemSetup")
    page.click("#dismissSetup")
    page.reload()
    expect(loc("#wizard")).to_be_hidden()
    expect(loc("#upcoming")).to_contain_text("No upcoming")
    loc("#ideas button").first.click()
    expect(loc("[name=source]")).to_have_value("Delhi")
    page.click("#swap")
    expect(loc("[name=source]")).to_have_value("Mumbai")
    page.select_option("[name=travel_class]", "1A")
    expect(loc("#opening")).to_contain_text("unavailable")
    page.reload()
    expect(loc("#upcoming")).to_contain_text("No upcoming")
    expect(loc("#stations option").first).to_have_attribute("value", "New Delhi")
    page.fill("[name=source]", "NDLS")
    page.fill("[name=destination]", "BCT")
    expect(loc("#matches .item")).to_have_count(3)
    page.select_option("[name=travel_class]", "SL")
    expect(loc("#matches .item")).to_have_count(2)
    page.select_option("[name=travel_class]", "3A")
    page.click("#example")
    expect(loc("#matches b").first).to_contain_text("Sunrise")
    page.select_option("#order", "evening")
    expect(loc("#matches b").first).to_contain_text("Twilight")
    page.fill("#filter", "99003")
    page.click("#matches button")
    expect(loc("#selection")).to_contain_text("Moonlight")
    assert (
        page.evaluate(
            "(Date.parse(fields.journey_date.value)-Date.parse(fields.origin_date.value))/86400000"
        )
        == 1
    )
    page.click("#journey .primary")
    expect(loc("#upcoming")).to_contain_text("Moonlight")
    page.fill("#secret", "test-only-key-987")
    page.fill("#confirmSecret", "does-not-match")
    page.click("#access")
    expect(loc("#profileError")).to_contain_text("differ")
    page.fill("#confirmSecret", "test-only-key-987")
    page.click("#access")
    page.fill("[name=fullName]", "Demo Person")
    page.fill("[name=age]", "32")
    page.select_option("[name=gender]", "Female")
    page.select_option("[name=berth]", "Lower")
    page.click("#store")
    expect(loc("#people")).to_contain_text("Demo Person")
    assert "Demo Person" not in page.evaluate("JSON.stringify(localStorage)")
    page.get_by_text("Edit", exact=True).click()
    page.fill("[name=age]", "34")
    page.click("#store")
    expect(loc("#people")).to_contain_text("34")
    page.check("#people input")
    expect(loc("#checks")).to_contain_text("1 / 1")
    page.check("#verified")
    page.check("#review")
    expect(loc("#ready")).to_have_text("Demo ready")
    assert (
        loc("#prepare a").get_attribute("href")
        == "https://www.irctc.co.in/nget/train-search"
    )
    for width in [320, 390, 768, 1280]:
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
    with page.expect_response("**/api/journeys"):
        page.click("#journey .primary")
    expect(loc("#people input")).to_be_checked()
    page.reload()
    expect(loc("#private")).to_be_hidden()
    page.fill("#secret", "wrong-passphrase")
    page.click("#access")
    expect(loc("#profileError")).to_contain_text("Cannot unlock")
    page.fill("#secret", "test-only-key-987")
    page.click("#access")
    expect(loc("#people input")).to_be_checked()
    page.evaluate("lastInteraction -= 600001; checkVaultTimeout()")
    expect(loc("#private")).to_be_hidden()
    expect(loc("#people .item")).to_have_count(0)
    page.fill("#secret", "test-only-key-987")
    page.click("#access")
    expect(loc("#people input")).to_be_checked()
    page.get_by_text("Delete", exact=True).click()
    expect(loc("#people .item")).to_have_count(0)
    page.click("#notify")
    expect(loc("#notice")).to_contain_text("enabled")
    page.evaluate("""()=>{
        const opening=Date.parse(trips[0].opens);
        for(const m of [16,15,15,6,5,5,1,1,0]){
          offset=opening-Date.now()-m*60000;
          checkAlerts()
        }
        offset=0
    }""")
    assert len(page.evaluate("window.calls")) == 3
    expect(loc("#history .item")).to_have_count(3)
    page.click("#notify")
    expect(loc("#notice")).to_contain_text("In-page")
    page.click("#upcoming button:last-child")
    expect(loc("#upcoming")).to_contain_text("No upcoming")
    # The control panel drives a second, offline Chromium via the server.
    page.click("#demoTrip")
    page.select_option("#scenario", "alternate")
    page.click("#rosterTitle")
    loc("#fixtures input[type=checkbox]").first.uncheck()
    page.click("#saveRoster")
    page.click("#startAgent")
    expect(loc("#approve")).to_be_visible(timeout=20000)
    expect(loc("#runSummary")).to_contain_text("Test B, Test C")
    expect(loc("#runSummary")).to_contain_text("99002")
    page.click("#decisionsTab")
    expect(loc("#events")).to_contain_text("Skip 99001")
    page.click("#shots button:last-child")
    expect(loc("#preview")).to_be_visible()
    page.click("#dismiss")
    page.reload()
    expect(loc("#approve")).to_be_visible()
    page.click("#approve")
    expect(loc("#runSummary")).to_contain_text("SIM-", timeout=10000)
    expect(loc("#runProgress")).to_have_attribute("value", "100")
    expect(loc("#startAgent")).to_be_enabled()
    page.click("#demoTrip")
    page.click("#startAgent")
    expect(loc("#runSummary")).to_contain_text("Duplicate")
    page.fill("#instruction", "Patna to Delhi tomorrow in 3A")
    page.click("#startAgent")
    expect(loc("#approve")).to_be_visible(timeout=20000)
    page.click("#emergency")
    expect(loc("#runTitle")).to_have_text("Stopped")
    page.click("#archive summary")
    expect(loc("#pastRuns")).to_contain_text("Confirmed")
    expect(loc("#pastRuns")).to_contain_text("Failed")
    expect(loc("#startAgent")).to_be_enabled()
    # Phase 5 uses the test server and the disposable browser profile only.
    page.select_option("#model", "rules")
    page.route("**/api/chat", lambda route: route.abort(), times=1)
    page.fill("#chat input", "Delhi to Jaipur")
    page.press("#chat input", "Enter")
    expect(loc("#messages")).to_contain_text("Connection lost")
    expect(loc("#chat input")).to_be_enabled()
    page.click("#newChat")
    page.fill("#chat input", "Delhi to Jaipur")
    page.press("#chat input", "Enter")
    expect(loc("#messages")).to_contain_text("Please provide")
    page.fill("#chat input", "tomorrow evening in 3A budget 1800")
    page.press("#chat input", "Enter")
    expect(loc("#budget")).to_have_value("1800")
    expect(loc("#preference")).to_have_value("evening")
    expect(loc("[name=destination]")).to_have_value("Jaipur")
    page.click("#draftTrip")
    page.select_option("#scenario", "lost")
    page.click("#startAgent")
    expect(loc("#approve")).to_be_visible(timeout=20000)
    expect(loc("#events")).to_contain_text("Hold lost")
    expect(loc("#planSteps .waiting")).to_have_count(1)
    expect(loc("#rankings .rank")).to_have_count(3)
    expect(loc("#rankings")).to_contain_text("Selected")
    expect(loc("#clearMemory")).to_be_disabled()
    page.click("#approve")
    expect(loc("#planSteps .done")).to_have_count(6)
    expect(loc("#analytics")).to_contain_text("2confirmed")
    expect(loc("#startAgent")).to_be_enabled()
    page.reload()
    expect(loc("#budget")).to_have_value("1800")
    expect(loc("#model")).to_have_value("rules")
    expect(loc("#rankings")).to_contain_text("Selected")
    for width in [320, 390, 768, 1280]:
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
    with page.expect_navigation():
        page.click("#clearMemory")
    expect(loc("#budget")).to_have_value("")
    expect(loc("#pastRuns")).to_contain_text("No simulations")
    expect(loc("#analytics")).to_contain_text("0confirmed")
    expect(loc("#access")).to_contain_text("Unlock")
    assert not errors, errors
    browser.close()
    print("Dashboard smoke checks passed")
