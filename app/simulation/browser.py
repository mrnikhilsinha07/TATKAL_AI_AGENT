"""The automation has no caller-supplied URLs or network dependencies."""

import asyncio
import shutil
import secrets
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as BrowserTimeout

from .domain import Failure

SITE = "http://127.0.0.1/practice-rail/"
HTML = Path(__file__).with_name("rail.html").read_text(encoding="utf8")


async def sandbox(route):
    request = route.request
    if (
        request.url == SITE
        and request.method == "GET"
        and request.resource_type == "document"
    ):
        await route.fulfill(
            status=200, content_type="text/html; charset=utf-8", body=HTML
        )
    else:
        await route.abort()


async def search(page, run, options, pnr):
    trip = run.report["trip"]
    await page.goto(SITE, wait_until="domcontentloaded")
    await page.evaluate(
        "data => setup(data)",
        dict(
            options=options,
            trip=trip,
            profiles=[p.model_dump() for p in run.request.profiles],
            lose_first=run.request.scenario == "lost",
            decline=run.request.scenario == "decline",
            pnr=pnr,
        ),
    )
    for selector, key in [
        ("from", "source"),
        ("to", "destination"),
        ("date", "journey_date"),
        ("cabin", "travel_class"),
    ]:
        await page.fill("#" + selector, trip[key])
    await run.capture(page, "Search")
    await page.click("#find")
    await page.wait_for_selector("#results")
    await run.capture(page, "Availability")


async def workflow(run, options):
    pnr = "SIM-" + secrets.token_hex(6).upper()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=shutil.which("chromium"), timeout=12000
        )
        try:
            context = await browser.new_context(
                offline=True,
                service_workers="block",
                accept_downloads=False,
                viewport={"width": 960, "height": 540},
            )
            await context.route("**/*", sandbox)
            page = await context.new_page()
            page.set_default_timeout(4500)
            for attempt in range(2):
                try:
                    await search(page, run, options, pnr)
                    break
                except BrowserTimeout:
                    if attempt:
                        raise
                    run.log("Search timed out. Retrying once in the offline simulator.")
            if not options:
                raise Failure("No simulated services for this route and class.")
            run.advance("observe")
            for t in options:
                run.check()
                if t["over"]:
                    run.log(f'Skip {t["number"]}: exceeds budget.', decision=True)
                    continue
                row = page.locator(f'article[data-number="{t["number"]}"]')
                seats = int(await row.get_attribute("data-seats"))
                if seats < len(run.report["party"]):
                    run.log(
                        f'Skip {t["number"]}: {seats} simulated seats remaining.',
                        decision=True,
                    )
                    continue
                await row.locator("button").click()
                if await row.get_attribute("data-lost") == "yes":
                    run.lost(t)
                    continue
                run.choose(t)
                run.log(f'Score {t["score"]}/100 · {t["reason"]}', decision=True)
                break
            else:
                raise Failure("No matching train has enough simulated seats.")
            for alias in run.report["party"]:
                await page.locator(f'input[value="{alias}"]').check()
            await run.capture(page, "Passengers")
            await page.click("#continue")
            await page.wait_for_selector("#gateway")
            await run.capture(page, "Review")
            await run.approval()
            run.check()
            # Irreversible steps are never retried.
            await page.click("#pay")
            await page.wait_for_selector("#receipt")
            if not (await page.inner_text("#ticket")).startswith(pnr):
                await run.capture(page, "Declined")
                raise Failure("Mock payment declined. No ticket issued.")
            run.advance("evaluate")
            trip = run.report["trip"]
            expected = [
                pnr,
                f'{trip["source"]} → {trip["destination"]}',
                f'Service{t["number"]} · {t["name"]}',
                f'Boarding{trip["journey_date"]} · {t["departure"]} IST',
                f'Passengers · {trip["travel_class"]}' + ", ".join(run.report["party"]),
                f'Mock fare{t["fare"]} test credits',
            ]
            receipt = await page.locator(
                "#ticket strong, #ticket .route, #ticket .ticket-grid > div"
            ).all_text_contents()
            if receipt != expected:
                raise Failure(
                    "Receipt differs from the approved simulation. No ticket issued."
                )
            await run.finish(page, pnr)
        finally:
            await browser.close()
