"""Chapter Shifts web layer: FastAPI + a GraphQL endpoint for
scenario/state, per the owner's demo stack standard. All game rules
live in engine.py; this module only translates GraphQL calls into
engine moves and persists shift state to a JSON file so a refresh or
a server restart does not lose a learner's shift.
"""
import json
import os
from pathlib import Path

import strawberry
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from strawberry.fastapi import GraphQLRouter

from .engine import GameError, Shift, load_pack

BASE = Path(__file__).resolve().parents[2]
PACKS_DIR = Path(os.environ.get("CHAPTER_SHIFTS_PACKS", BASE / "packs"))
DATA_DIR = Path(os.environ.get("CHAPTER_SHIFTS_DATA", BASE / "data"))
STATE_FILE = DATA_DIR / "shifts.json"
FRONTEND_DIST = BASE / "frontend" / "dist"

PACKS = {}
for p in sorted(PACKS_DIR.glob("*.json")):
    pack = load_pack(p)
    PACKS[pack["pack_id"]] = pack

SHIFTS = {}


def persist():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    data = {}
    for sid, shift in SHIFTS.items():
        data[sid] = {
            "pack_id": shift.pack["pack_id"],
            "budget_spent": shift.budget_spent,
            "opened": shift.opened,
            "decisions": shift.decisions,
            "flags": sorted(shift.flags),
            "resolved": {k: v for k, v in shift.resolved.items()},
        }
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(STATE_FILE)


def restore():
    if not STATE_FILE.exists():
        return
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return
    for sid, rec in data.items():
        pack = PACKS.get(rec["pack_id"])
        if not pack:
            continue
        shift = Shift(pack)
        shift.id = sid
        shift.budget_spent = rec["budget_spent"]
        shift.opened = rec["opened"]
        shift.decisions = rec["decisions"]
        shift.flags = set(rec["flags"])
        shift.resolved = rec.get("resolved", {})
        SHIFTS[sid] = shift


restore()


def get_shift(shift_id):
    shift = SHIFTS.get(shift_id)
    if shift is None:
        raise GameError(f"unknown shift {shift_id}")
    return shift


# -- GraphQL types ---------------------------------------------------------

@strawberry.type
class PackSummary:
    pack_id: str
    title: str
    topic_code: str
    topic_title: str
    briefing: str
    budget_minutes: int
    beat_count: int


@strawberry.type
class EvidenceState:
    id: str
    label: str
    cost_minutes: int
    diagnostic_value: int
    opened: bool
    content: str | None


@strawberry.type
class ActionState:
    id: str
    label: str


@strawberry.type
class BeatState:
    id: str
    time: str
    kind: str
    status: str
    title: str
    alert_text: str | None
    origin_note: str | None
    truth: str | None
    can_decide: bool
    chosen_action_id: str | None
    outcome_note: str | None
    evidence: list[EvidenceState]
    actions: list[ActionState]


@strawberry.type
class ShiftState:
    id: str
    pack_id: str
    title: str
    budget_total: int
    budget_spent: int
    budget_remaining: int
    complete: bool
    beats: list[BeatState]


@strawberry.type
class LessonRef:
    part: str
    segment: str
    label: str
    video_url: str | None
    timestamp: str | None


@strawberry.type
class MissedTell:
    label: str
    why_it_matters: str


@strawberry.type
class TimelineEntry:
    beat_id: str
    time: str
    title: str
    truth: str
    evidence_opened: list[str]
    action_label: str
    action_grade: str
    decision_score: float
    evidence_discipline: float
    action_note: str
    concept: str
    missed_tell: MissedTell | None
    lesson_ref: LessonRef
    origin_note: str | None


@strawberry.type
class ScoreBlock:
    evidence_discipline: float
    decision_quality: float
    discrimination: float
    attacks_total: int
    attacks_caught: int
    benign_total: int
    benign_passed: int
    false_alarms: int
    budget_spent: int
    budget_total: int


@strawberry.type
class ReportCardEntry:
    objective_id: str
    objective_text: str
    verdict: str
    decision_mean: float
    evidence_discipline: float


@strawberry.type
class CaseCard:
    beat_id: str
    title: str
    text: str
    source_label: str
    source_url: str


@strawberry.type
class Debrief:
    pack_id: str
    title: str
    scores: ScoreBlock
    discrimination_readout: str
    timeline: list[TimelineEntry]
    report_card: list[ReportCardEntry]
    case_cards: list[CaseCard]
    playbook_prefill: str | None


def to_shift_state(shift):
    s = shift.state()
    return ShiftState(
        id=s["id"], pack_id=s["pack_id"], title=s["title"],
        budget_total=s["budget_total"], budget_spent=s["budget_spent"],
        budget_remaining=s["budget_remaining"], complete=s["complete"],
        beats=[BeatState(
            id=b["id"], time=b["time"], kind=b["kind"],
            status=b["status"], title=b["title"],
            alert_text=b["alert_text"], origin_note=b["origin_note"],
            truth=b["truth"], can_decide=b["can_decide"],
            chosen_action_id=b["chosen_action_id"],
            outcome_note=b["outcome_note"],
            evidence=[EvidenceState(**e) for e in b["evidence"]],
            actions=[ActionState(**a) for a in b["actions"]],
        ) for b in s["beats"]],
    )


def to_debrief(shift):
    d = shift.debrief()
    return Debrief(
        pack_id=d["pack_id"], title=d["title"],
        scores=ScoreBlock(**d["scores"]),
        discrimination_readout=d["discrimination_readout"],
        timeline=[TimelineEntry(
            beat_id=t["beat_id"], time=t["time"], title=t["title"],
            truth=t["truth"], evidence_opened=t["evidence_opened"],
            action_label=t["action_label"],
            action_grade=t["action_grade"],
            decision_score=t["decision_score"],
            evidence_discipline=t["evidence_discipline"],
            action_note=t["action_note"], concept=t["concept"],
            missed_tell=MissedTell(**t["missed_tell"])
            if t["missed_tell"] else None,
            lesson_ref=LessonRef(
                part=t["lesson_ref"]["part"],
                segment=t["lesson_ref"]["segment"],
                label=t["lesson_ref"]["label"],
                video_url=t["lesson_ref"]["video_url"],
                timestamp=t["lesson_ref"]["timestamp"]),
            origin_note=t["origin_note"],
        ) for t in d["timeline"]],
        report_card=[ReportCardEntry(**r) for r in d["report_card"]],
        case_cards=[CaseCard(**c) for c in d["case_cards"]],
        playbook_prefill=d["playbook_prefill"],
    )


@strawberry.type
class Query:
    @strawberry.field
    def packs(self) -> list[PackSummary]:
        return [PackSummary(
            pack_id=p["pack_id"], title=p["title"],
            topic_code=p["topic_code"], topic_title=p["topic_title"],
            briefing=p["briefing"], budget_minutes=p["budget_minutes"],
            beat_count=len(p["beats"])) for p in PACKS.values()]

    @strawberry.field
    def shift(self, shift_id: str) -> ShiftState:
        return to_shift_state(get_shift(shift_id))

    @strawberry.field
    def debrief(self, shift_id: str) -> Debrief:
        return to_debrief(get_shift(shift_id))


@strawberry.type
class Mutation:
    @strawberry.mutation
    def start_shift(self, pack_id: str) -> ShiftState:
        pack = PACKS.get(pack_id)
        if pack is None:
            raise GameError(f"unknown pack {pack_id}")
        shift = Shift(pack)
        SHIFTS[shift.id] = shift
        persist()
        return to_shift_state(shift)

    @strawberry.mutation
    def open_evidence(self, shift_id: str, beat_id: str,
                      evidence_id: str) -> ShiftState:
        shift = get_shift(shift_id)
        shift.open_evidence(beat_id, evidence_id)
        persist()
        return to_shift_state(shift)

    @strawberry.mutation
    def decide(self, shift_id: str, beat_id: str,
               action_id: str) -> ShiftState:
        shift = get_shift(shift_id)
        shift.decide(beat_id, action_id)
        persist()
        return to_shift_state(shift)


schema = strawberry.Schema(query=Query, mutation=Mutation)

app = FastAPI(title="Chapter Shifts")
app.include_router(GraphQLRouter(schema), prefix="/graphql")


@app.get("/healthz")
def healthz():
    return {"ok": True, "packs": sorted(PACKS)}


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(
        directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND_DIST / "index.html")
