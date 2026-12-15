"""Single-user control plane. Serialize stop, approval and final ticket issuance."""

import asyncio
import copy
from contextlib import asynccontextmanager
import logging
import threading
import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response
from playwright.async_api import Error as BrowserError
from pydantic import BaseModel, ConfigDict

from app.journey import now
from . import storage
from .browser import workflow
from .domain import Instruction, Failure, plan, candidates

lock = threading.RLock()
active = None
APPROVAL_SECONDS = 120


@asynccontextmanager
async def lifespan(app):
    storage.interrupt_stale()
    yield
    with lock:
        if active and active.report["status"] in {"running", "waiting", "paying"}:
            active.stop(True)


router = APIRouter(prefix="/api/simulation", lifespan=lifespan)


class Run:
    def __init__(self, request):
        self.request = request
        self.cancelled = threading.Event()
        self.approved = threading.Event()
        self.report = dict(
            id=uuid4().hex,
            started=now().isoformat(),
            status="running",
            progress=0,
            events=[],
            frames=[],
            scenario=request.scenario,
        )

    def check(self):
        if self.cancelled.is_set():
            raise Failure("Stopped before ticket issuance.")

    def event(self, text, decision=False):
        self.report["events"].append(
            dict(time=now().isoformat(), text=text, decision=decision)
        )

    def log(self, text, decision=False, **updates):
        with lock:
            self.check()
            self.report.update(updates)
            self.event(text, decision)
            storage.record(self.report)

    def stop(self, emergency):
        if self.report["status"] not in {"running", "waiting", "paying"}:
            raise HTTPException(409, "Run has already ended.")
        self.cancelled.set()
        self.approved.clear()
        self.report.update(
            status="stopped",
            reason="Emergency stop" if emergency else "Stopped by user",
        )
        self.event(self.report["reason"] + ". Payment authorization void.")
        storage.record(self.report)
        if (
            emergency
            and hasattr(self, "task")
            and not self.task.done()
            and not self.loop.is_closed()
        ):
            self.loop.call_soon_threadsafe(self.task.cancel)

    def choose(self, t):
        self.log(
            f'Choose {t["number"]} · {t["name"]} · {t["minutes"]} min · {t["seats"]} simulated seats.',
            decision=True,
            number=t["number"],
            train=t["name"],
            fare=t["fare"],
            departure=t["departure"],
        )

    async def capture(self, page, stage):
        image = await page.screenshot(type="jpeg", quality=82, full_page=True)
        with lock:
            self.check()
            if stage not in self.report["frames"]:
                self.report["frames"].append(stage)
            self.report["progress"] = len(self.report["frames"]) * 18
            self.event(stage + " captured.")
            storage.record(self.report, stage, image)

    async def approval(self):
        self.deadline = time.monotonic() + APPROVAL_SECONDS
        self.log(
            "Awaiting explicit mock payment approval for up to two minutes.",
            status="waiting",
        )
        async with asyncio.timeout(APPROVAL_SECONDS):
            while not self.approved.is_set():
                self.check()
                await asyncio.sleep(0.1)
        self.check()

    async def finish(self, page, pnr):
        image = await page.screenshot(type="jpeg", quality=82, full_page=True)
        with lock:
            self.check()
            if not self.approved.is_set() or self.report["status"] != "paying":
                raise Failure("Approval required.")
            if self.report["trip"]["journey_date"] < now().date().isoformat():
                raise Failure("Journey date has passed.")
            final = copy.deepcopy(self.report)
            final.update(status="confirmed", progress=100, pnr=pnr)
            final["frames"].append("Confirmation")
            final["events"].append(
                dict(
                    time=now().isoformat(),
                    text="Simulated ticket issued · " + pnr,
                    decision=False,
                )
            )
            storage.issue(final, image)
            self.report = final

    async def execute(self):
        self.loop = asyncio.get_running_loop()
        self.task = asyncio.current_task()
        self.check()
        trip, preference, mode = await asyncio.to_thread(plan, self.request)
        party = [p.alias for p in self.request.profiles[: trip.passengers]]
        self.log(
            f"{mode}: {trip.source} → {trip.destination}, {trip.journey_date}, {trip.travel_class}.",
            trip=trip.model_dump(mode="json"),
            party=party,
            progress=8,
        )
        with storage.ledger() as db:
            options = candidates(
                trip,
                preference,
                self.request.scenario,
                storage.inventory(db, self.report),
            )
        self.log(
            "Auto-selected "
            + ", ".join(party)
            + ". Rank by "
            + (trip.train or preference)
            + ", then duration.",
            decision=True,
        )
        self.log("Starting isolated Chromium. Simulated inventory only.")
        async with asyncio.timeout(APPROVAL_SECONDS + 60):
            await workflow(self, options)

    def worker(self):
        global active
        reason = None
        try:
            asyncio.run(self.execute())
        except Failure as exc:
            reason = str(exc)
        except TimeoutError:
            reason = (
                "Approval expired."
                if self.report["status"] == "waiting"
                else "Simulation timed out."
            )
        except BrowserError:
            reason = "Browser step failed. Check Chromium installation and retry."
        except asyncio.CancelledError:
            reason = "Simulation cancelled."
        except Exception:
            logging.exception("Simulator failed")
            reason = "Simulation error. Check local server logs."
        finally:
            with lock:
                active = None
                if reason and self.report["status"] not in {"stopped", "confirmed"}:
                    self.log(reason, status="failed", reason=reason)


class Control(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirm: bool = False


@router.post("/runs", status_code=202)
def start(request: Instruction):
    global active
    with lock:
        if active:
            raise HTTPException(409, "Another simulation is running or closing.")
        run = Run(request)
        run.log("Validating journey and test roster.")
        active = run
        threading.Thread(target=run.worker, daemon=True).start()
        return {"id": run.report["id"]}


@router.get("/runs")
def runs():
    with lock:
        return {
            "active": active.report["id"] if active else None,
            "runs": storage.history(),
        }


@router.post("/runs/{key}/{command}")
def control(key: str, command: str, body: Control):
    with lock:
        if not active or active.report["id"] != key:
            raise HTTPException(409, "This run is no longer active.")
        if command == "approve":
            if (
                not body.confirm
                or active.report["status"] != "waiting"
                or time.monotonic() >= active.deadline
            ):
                raise HTTPException(
                    409, "Explicit confirmation required at the payment step."
                )
            active.log(
                "User approved test credits. No real charge.",
                status="paying",
                progress=85,
            )
            active.approved.set()
        elif command in {"stop", "emergency"}:
            active.stop(command == "emergency")
        else:
            raise HTTPException(404, "Unknown action")
        return {"status": active.report["status"]}


@router.get("/frames/{key}/{stage}")
def frame(key: str, stage: str):
    with storage.ledger() as db:
        row = db.execute(
            "SELECT image FROM frames WHERE run=? AND stage=?", (key, stage)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Screenshot not found")
    return Response(
        row[0], media_type="image/jpeg", headers={"Cache-Control": "no-store"}
    )
