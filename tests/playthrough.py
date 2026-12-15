#!/usr/bin/env python3
"""End-to-end playthrough verification for Chapter Shifts.

Drives the running server over GraphQL exactly as the frontend does,
and asserts the design's load-bearing behaviours:

  1. Decisions are locked until evidence is opened; unopened evidence
     content and un-reached alerts are never leaked by the API.
  2. A best-path playthrough completes with perfect decision quality
     and discrimination, a five-objective report card, five case cards
     and the best playbook pre-fill.
  3. A block-everything playthrough is punished by the discrimination
     readout (false alarms counted, component score drops).
  4. A wrong call on the MFA-fatigue beat visibly seeds its afternoon
     consequence (the mailbox-rule beat arrives in its attack variant,
     carrying its origin note).
  5. The evidence budget binds, its reserve refuses a greedy open, and
     the shift still cannot be soft-locked: it remains completable.
  6. The debrief stays shut until the shift is complete.

Usage: python3 tests/playthrough.py [base_url]
Exit 0 = all scenarios PASS.
"""
import json
import sys
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791"
PACK = json.loads((Path(__file__).resolve().parent.parent
                   / "packs" / "csb-1.02.json").read_text("utf-8"))

FAILURES = []


def check(cond, label):
    print(("  ok  " if cond else " FAIL ") + label)
    if not cond:
        FAILURES.append(label)


def gql(query, expect_error=False):
    req = urllib.request.Request(
        BASE + "/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        body = json.loads(resp.read())
    if expect_error:
        return body
    if "errors" in body:
        raise AssertionError(f"GraphQL error: {body['errors']}")
    return body["data"]


STATE_Q = """{ shift(shiftId: "%s") { id budgetRemaining complete beats {
  id time status title alertText originNote truth canDecide
  chosenActionId outcomeNote
  evidence { id label costMinutes diagnosticValue opened content }
  actions { id label } } } }"""

DEBRIEF_Q = """{ debrief(shiftId: "%s") {
  scores { evidenceDiscipline decisionQuality discrimination
    attacksTotal attacksCaught benignTotal benignPassed falseAlarms
    budgetSpent budgetTotal }
  discriminationReadout playbookPrefill
  timeline { beatId truth actionGrade decisionScore originNote
    missedTell { label } }
  reportCard { objectiveId verdict decisionMean evidenceDiscipline }
  caseCards { beatId title } } }"""


def start():
    d = gql('mutation { startShift(packId: "csb-1.02") { id } }')
    return d["startShift"]["id"]


def state(sid):
    return gql(STATE_Q % sid)["shift"]


def current(st):
    for b in st["beats"]:
        if b["status"] == "open":
            return b
    return None


def open_ev(sid, beat_id, ev_id, expect_error=False):
    q = ('mutation { openEvidence(shiftId: "%s", beatId: "%s", '
         'evidenceId: "%s") { id } }') % (sid, beat_id, ev_id)
    return gql(q, expect_error=expect_error)


def decide(sid, beat_id, action_id, expect_error=False):
    q = ('mutation { decide(shiftId: "%s", beatId: "%s", '
         'actionId: "%s") { id } }') % (sid, beat_id, action_id)
    return gql(q, expect_error=expect_error)


def pack_view(beat_id, state_title):
    for beat in PACK["beats"]:
        if beat["id"] != beat_id:
            continue
        if beat.get("conditional"):
            for v in beat["variants"]:
                if v["title"] == state_title:
                    return v
            raise AssertionError(f"no variant titled {state_title}")
        return beat
    raise AssertionError(f"no beat {beat_id}")


def action_by_grade(view, grade):
    for a in view["actions"]:
        if a["grade"] == grade:
            return a["id"]
    raise AssertionError(f"no {grade} action")


def open_top_evidence(sid, st):
    """Open the single most diagnostic item on the current beat
    (cheapest among the most diagnostic)."""
    beat = current(st)
    view = pack_view(beat["id"], beat["title"])
    evs = sorted(view["evidence"],
                 key=lambda e: (-e["diagnostic_value"], e["cost_minutes"]))
    open_ev(sid, beat["id"], evs[0]["id"])
    return state(sid)


def play_beat(sid, st, grade_for):
    beat = current(st)
    view = pack_view(beat["id"], beat["title"])
    st = open_top_evidence(sid, st)
    decide(sid, beat["id"], action_by_grade(view, grade_for(view)))
    return state(sid)


def finish(sid, st, grade_for):
    while not st["complete"]:
        st = play_beat(sid, st, grade_for)
    return st


def scenario_lock_and_secrecy():
    print("scenario: decision lock + no leaked content")
    sid = start()
    st = state(sid)
    b1, b2 = st["beats"][0], st["beats"][1]
    check(b2["title"] == "Incoming alert" and b2["alertText"] is None,
          "un-reached alert leaks nothing (title/text hidden)")
    check(all(e["content"] is None for e in b1["evidence"]),
          "unopened evidence content is null")
    check(b1["canDecide"] is False, "canDecide false before evidence")
    r = decide(sid, b1["id"], "act-name-spraying", expect_error=True)
    check("errors" in r, "decide before evidence is refused")
    open_ev(sid, b1["id"], "ev-accounts-pattern")
    st = state(sid)
    ev = st["beats"][0]["evidence"][0]
    check(ev["opened"] and ev["content"], "opened evidence reveals content")
    check(st["beats"][0]["canDecide"] is True,
          "canDecide true after first evidence")
    decide(sid, b1["id"], "act-name-spraying")
    st = state(sid)
    check(st["beats"][0]["truth"] == "attack",
          "truth revealed only after the decision")


def scenario_best_path():
    print("scenario: best path")
    sid = start()
    st = finish(sid, state(sid), lambda view: "best")
    check(st["complete"], "shift completes")
    d = gql(DEBRIEF_Q % sid)["debrief"]
    s = d["scores"]
    check(s["decisionQuality"] == 1.0, "decision quality is 1.0")
    check(s["discrimination"] == 1.0, "discrimination is 1.0")
    check(s["attacksCaught"] == s["attacksTotal"] == 5,
          "all 5 attacks caught")
    check(s["falseAlarms"] == 0 and s["benignPassed"] == s["benignTotal"],
          "no false alarms; all benign events passed")
    check(0 < s["evidenceDiscipline"] <= 1.0,
          "evidence discipline reported separately")
    check(len(d["reportCard"]) == 5, "report card has five objectives")
    check(all(r["verdict"] == "Met" for r in d["reportCard"]),
          "all objectives Met on the best path")
    check(len(d["caseCards"]) == 5, "five real-world case cards")
    check(d["playbookPrefill"] == PACK["playbook_prefill"]["best"],
          "playbook pre-fill is the best-policy draft")
    b9 = [t for t in d["timeline"] if t["beatId"] == "beat-09-mailbox-rule"]
    check(b9 and b9[0]["truth"] == "benign",
          "clean morning means the afternoon rule is Priya's tidy-up")
    check(all(t["missedTell"] for t in d["timeline"][:1]),
          "missed-tell annotation present where evidence was skipped")


def scenario_block_everything():
    print("scenario: block-everything is punished")
    sid = start()
    st = state(sid)
    while not st["complete"]:
        beat = current(st)
        view = pack_view(beat["id"], beat["title"])
        grade = "harmful" if view["truth"] == "benign" else "best"
        st = play_beat(sid, st, lambda v, g=grade: g)
    d = gql(DEBRIEF_Q % sid)["debrief"]
    s = d["scores"]
    check(s["falseAlarms"] == s["benignTotal"] == 4,
          "every benign event false-alarmed (4 of 4)")
    check(s["discrimination"] < 0.6,
          f"discrimination drops to {s['discrimination']:.2f}")
    check("False alarms raised: 4" in d["discriminationReadout"],
          "readout names the false alarms in plain words")


def scenario_fatigue_failure():
    print("scenario: the 10:05 call seeds the 15:30 consequence")
    sid = start()
    st = state(sid)
    st = play_beat(sid, st, lambda v: "best")   # beat 1
    st = play_beat(sid, st, lambda v: "best")   # beat 2
    beat = current(st)                          # beat 3, MFA fatigue
    open_ev(sid, beat["id"], "ev-session-list")
    decide(sid, beat["id"], "act-fatigue-monitor")  # harmful: do nothing
    st = state(sid)
    while True:
        beat = current(st)
        if beat["id"] == "beat-09-mailbox-rule":
            break
        st = play_beat(sid, st, lambda v: "best")
    check(beat["title"] == "The rule nobody at the firm wrote",
          "consequence beat arrives in its attack variant")
    check(bool(beat["originNote"]),
          "consequence beat carries its origin note")
    st = finish(sid, st, lambda v: "best")
    d = gql(DEBRIEF_Q % sid)["debrief"]
    t3 = [t for t in d["timeline"] if t["beatId"] == "beat-03-mfa-fatigue"]
    t9 = [t for t in d["timeline"] if t["beatId"] == "beat-09-mailbox-rule"]
    check(t3 and t3[0]["decisionScore"] == 0.0,
          "the failed beat scores zero in the replay")
    check(t9 and t9[0]["truth"] == "attack" and t9[0]["originNote"],
          "debrief ties the afternoon attack to the morning call")


def scenario_budget_reserve():
    print("scenario: budget binds, reserve protects, no soft-lock")
    sid = start()
    st = state(sid)
    refused = None
    while not st["complete"] and refused is None:
        beat = current(st)
        view = pack_view(beat["id"], beat["title"])
        for ev in sorted(beat["evidence"],
                         key=lambda e: -e["costMinutes"]):
            if ev["opened"]:
                continue
            r = open_ev(sid, beat["id"], ev["id"], expect_error=True)
            if "errors" in r:
                refused = r["errors"][0]["message"]
                break
            st = state(sid)
            beat = current(st)
        if refused is not None:
            break
        decide(sid, beat["id"], action_by_grade(view, "best"))
        st = state(sid)
    check(refused is not None and "reserve" in refused,
          "a greedy open is eventually refused by the reserve")
    # Play out the whole shift opening only the cheapest look per beat:
    # the reserve guarantees this always remains possible.
    while not st["complete"]:
        beat = current(st)
        view = pack_view(beat["id"], beat["title"])
        cheapest = min(view["evidence"], key=lambda e: e["cost_minutes"])
        if not any(e["opened"] for e in beat["evidence"]):
            open_ev(sid, beat["id"], cheapest["id"])
        decide(sid, beat["id"], action_by_grade(view, "best"))
        st = state(sid)
    check(st["complete"], "shift still completes after the refusal")


def scenario_debrief_gate():
    print("scenario: debrief stays shut mid-shift")
    sid = start()
    r = gql(DEBRIEF_Q % sid, expect_error=True)
    check("errors" in r, "debrief before completion is refused")


def main():
    scenario_lock_and_secrecy()
    scenario_best_path()
    scenario_block_everything()
    scenario_fatigue_failure()
    scenario_budget_reserve()
    scenario_debrief_gate()
    if FAILURES:
        print(f"\nPLAYTHROUGH: FAIL ({len(FAILURES)} checks)")
        return 1
    print("\nPLAYTHROUGH: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
