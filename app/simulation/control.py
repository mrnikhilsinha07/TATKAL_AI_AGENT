"""Single-user control plane. Serialize stop, approval and final ticket issuance."""

import asyncio
import copy
from contextlib import asynccontextmanager
import logging
import threading
import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response, Request
from playwright.async_api import Error as BrowserError
from pydantic import BaseModel, ConfigDict

from app.journey import now
from . import storage
from .browser import workflow
from .domain import Instruction, Failure, interpret_request, plan_journey, candidates
from app.agent import TOOLS, MODEL

lock = threading.RLock()
active = None
APPROVAL_SECONDS = 120


@asynccontextmanager
async def lifespan(app):
    storage.interrupt_stale()
    try:
        yield
    finally:
        with lock:
            closing = active
            if closing and closing.report["status"] in {"running", "waiting", "paying"}:
                closing.stop(True)
        if closing:
            await asyncio.to_thread(closing.thread.join, 16)


router = APIRouter(prefix="/api/simulation", lifespan=lifespan)


def task_list(calls):
    return [
        dict(name=name, status="pending") for name in (*calls, "observe", "evaluate")
    ]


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
            tasks=task_list(TOOLS),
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

    def advance(self, name):
        with lock:
            self.check()
            for step in self.report["tasks"]:
                if step["status"] in {"running", "waiting"}:
                    step["status"] = "done"
                if step["name"] == name:
                    step["status"] = "running"
            self.log("Task: " + name.replace("_", " "))

    def mark(self, status):
        for step in self.report["tasks"]:
            if step["status"] in {"running", "waiting"}:
                step["status"] = status
            elif step["status"] == "pending":
                step["status"] = "skipped"

    def stop(self, emergency):
        if self.report["status"] not in {"running", "waiting", "paying"}:
            raise HTTPException(409, "Run has already ended.")
        self.mark("stopped")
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

    def lost(self, t):
        with lock:
            self.check()
            t.update(eligible=False, seats=0, score=t["score"] - t["parts"]["seats"])
            t["parts"]["seats"] = 0
            t["reason"] = t["reason"].rsplit(" · ", 1)[0] + " · Seat hold expired"
            self.log(
                f'Hold lost on {t["number"]}. Trying the next eligible service.',
                decision=True,
                recovered=True,
            )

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

    def mark_waiting(self):
        for step in self.report["tasks"]:
            if step["status"] == "running":
                step["status"] = "waiting"

    async def approval(self):
        with lock:
            self.check()
            self.mark_waiting()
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
            if (
                self.report["budget"] is not None
                and self.report["fare"] > self.report["budget"]
            ):
                raise Failure("Fare exceeds the approved budget.")
            final = copy.deepcopy(self.report)
            final["tasks"][-1]["status"] = "done"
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

    async def plan_tool(self):
        self.trip, self.preference, self.budget = plan_journey(
            self.request, self.fields
        )
        self.log(
            f"{self.mode}: {self.trip.source} → {self.trip.destination}, {self.trip.journey_date}, {self.trip.travel_class}.",
            trip=self.trip.model_dump(mode="json"),
            budget=self.budget,
            preference=self.preference,
            progress=8,
        )

    async def passenger_tool(self):
        party = [p.alias for p in self.request.profiles[: self.trip.passengers]]
        self.log("Auto-selected " + ", ".join(party) + ".", decision=True, party=party)

    async def search_tool(self):
        with storage.ledger() as db:
            occupied = storage.inventory(db, self.report)
        self.options = candidates(
            self.trip, self.preference, self.request.scenario, occupied, self.budget
        )
        self.log(
            f"Rank by {self.preference}, fare, timing and seat count. "
            + (f"Cap: {self.budget} credits." if self.budget else "No budget cap."),
            decision=True,
            recommendations=self.options,
            progress=14,
        )
        if not self.options:
            raise Failure("No simulated services for this route and class.")
        if all(t["over"] for t in self.options):
            minimum = min(t["fare"] for t in self.options)
            raise Failure(
                f"No train within budget. Minimum is {minimum} test credits for this party."
            )

    async def reservation_tool(self):
        with storage.ledger() as db:
            storage.inventory(db, self.report)
        self.log("Starting isolated Chromium. Simulated inventory only.")
        async with asyncio.timeout(APPROVAL_SECONDS + 60):
            await workflow(self, self.options)

    async def execute(self):
        self.loop = asyncio.get_running_loop()
        self.task = asyncio.current_task()
        self.advance("plan_journey")
        self.fields, self.mode, calls = await asyncio.to_thread(
            interpret_request, self.request
        )
        # Tools share validated state. Model output never specifies URLs,
        # browser selectors, payment approval, functions or arbitrary arguments.
        tools = {
            "plan_journey": self.plan_tool,
            "select_passengers": self.passenger_tool,
            "search_trains": self.search_tool,
            "reserve_simulated": self.reservation_tool,
        }
        with lock:
            self.check()
            self.report["tasks"] = task_list(calls)
            self.report["model"] = (
                (self.request.model or MODEL)
                if self.mode == "Ollama"
                else "Local rules"
            )
        for name in calls:
            self.advance(name)
            await tools[name]()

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
            logging.error("Simulator failed unexpectedly")
            reason = "Simulation error. Check local server logs."
        finally:
            with lock:
                active = None
                if reason and self.report["status"] not in {"stopped", "confirmed"}:
                    self.mark("failed")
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
        run.thread = threading.Thread(target=run.worker, daemon=True)
        run.thread.start()
        return {"id": run.report["id"]}


@router.get("/runs")
def runs(request: Request, response: Response):
    with lock:
        # Writes and transitions are serialized by this same lock.
        tag = f'W/"{storage.revision}-{int(active is not None)}"'
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers={"ETag": tag})
        response.headers["ETag"] = tag
        return {
            "active": active.report["id"] if active else None,
            "runs": storage.history(),
            "analytics": storage.analytics(),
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
            for task in active.report["tasks"]:
                if task["status"] == "waiting":
                    task["status"] = "running"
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


@router.post("/clear")
def clear(body: Control):
    with lock:
        if active or not body.confirm:
            raise HTTPException(
                409, "Finish the active simulation and explicitly confirm memory reset."
            )
        storage.clear_memory()
        return {"cleared": True}
