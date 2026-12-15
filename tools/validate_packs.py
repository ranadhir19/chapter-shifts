#!/usr/bin/env python3
"""Validate Chapter Shifts scenario packs.

A pack is data, not code: beats, evidence trays, graded action sets,
consequence links and debrief annotations for one chapter game. This
validator is the pack's harness gate — a pack that fails it does not ship.

Checks: schema shape; unique ids; every beat tagged to declared chapter
objectives; evidence priced and weighted; action grades consistent with
scores; consequence flags produced before they are consumed (no dangling
links in either direction); benign share of the queue in the 30-55% band
on every consequence path; the evidence budget binds (a player cannot
afford to open everything) while the key tell on every beat stays
affordable; case cards carry real https sources; no ASCII angle brackets
anywhere in pack text.

Usage: python3 validate_packs.py [pack.json ...]
With no arguments, validates every *.json in the packs directory beside
the games folder layout (../packs relative to this file) or, when run
from the companion repo, the *.json files in its own directory.
Exit 0 = all packs PASS.
"""
import json
import sys
from pathlib import Path

GRADE_SCORES = {"best": 1.0, "defensible": 0.5, "harmful": 0.0}
REQUIRED_TOP = ["pack_id", "schema_version", "title", "topic_code",
                "briefing", "budget_minutes", "objectives", "beats",
                "case_cards", "playbook_prefill"]


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def beat_views(beat):
    """Yield (variant_key, view) for a beat: one view per variant, or the
    beat itself when it is not conditional."""
    if beat.get("conditional"):
        for v in beat.get("variants", []):
            yield v.get("when_flag"), v
    else:
        yield None, beat


def check_beat(errors, pack_objectives, beat, view, where):
    for key in ("title", "alert_text", "truth", "evidence", "actions",
                "debrief_concept", "lesson_ref"):
        if key not in view:
            errors.append(f"{where}: missing {key}")
    if view.get("truth") not in ("attack", "benign", "policy"):
        errors.append(f"{where}: truth must be attack, benign or policy")
    tags = view.get("objectives", [])
    if not tags:
        errors.append(f"{where}: beat is not tagged to any objective")
    for t in tags:
        if t not in pack_objectives:
            errors.append(f"{where}: objective tag {t!r} not declared in pack")
    ev_ids = set()
    for ev in view.get("evidence", []):
        if ev["id"] in ev_ids:
            errors.append(f"{where}: duplicate evidence id {ev['id']}")
        ev_ids.add(ev["id"])
        if not isinstance(ev.get("cost_minutes"), int) or ev["cost_minutes"] <= 0:
            errors.append(f"{where}/{ev['id']}: cost_minutes must be a positive int")
        if ev.get("diagnostic_value") not in (1, 2, 3):
            errors.append(f"{where}/{ev['id']}: diagnostic_value must be 1, 2 or 3")
        if not ev.get("content") or not ev.get("why_it_matters"):
            errors.append(f"{where}/{ev['id']}: content and why_it_matters required")
    act_ids = set()
    grades = []
    for act in view.get("actions", []):
        if act["id"] in act_ids:
            errors.append(f"{where}: duplicate action id {act['id']}")
        act_ids.add(act["id"])
        g = act.get("grade")
        grades.append(g)
        if g not in GRADE_SCORES:
            errors.append(f"{where}/{act['id']}: unknown grade {g!r}")
        elif act.get("score") != GRADE_SCORES[g]:
            errors.append(f"{where}/{act['id']}: score {act.get('score')} "
                          f"does not match grade {g}")
        if not act.get("debrief_note"):
            errors.append(f"{where}/{act['id']}: debrief_note required")
    if len(act_ids) < 2:
        errors.append(f"{where}: a beat needs at least two actions")
    if grades.count("best") != 1:
        errors.append(f"{where}: exactly one best action required, "
                      f"found {grades.count('best')}")
    lr = view.get("lesson_ref") or {}
    if not lr.get("part") or not lr.get("segment"):
        errors.append(f"{where}: lesson_ref needs part and segment")


def validate(path):
    errors = []
    try:
        pack = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e:
        return [f"{path}: JSON does not parse: {e}"]
    for key in REQUIRED_TOP:
        if key not in pack:
            errors.append(f"missing top-level key {key}")
    if pack.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    objectives = {o["id"] for o in pack.get("objectives", [])}
    if not objectives:
        errors.append("pack declares no objectives")

    beats = pack.get("beats", [])
    beat_ids = [b["id"] for b in beats]
    if len(beat_ids) != len(set(beat_ids)):
        errors.append("duplicate beat ids")

    produced = {}   # flag -> earliest beat index that can set it
    consumed = {}   # flag -> beat index whose variant needs it
    covered_objectives = set()
    for idx, beat in enumerate(beats):
        for when_flag, view in beat_views(beat):
            where = f"{beat['id']}" + (f"[{when_flag}]" if when_flag else "")
            check_beat(errors, objectives, beat, view, where)
            covered_objectives.update(view.get("objectives", []))
            if when_flag:
                consumed[when_flag] = idx
            for act in view.get("actions", []):
                flag = act.get("sets_flag")
                if flag and flag not in produced:
                    produced[flag] = idx
    for flag, idx in consumed.items():
        if flag not in produced:
            errors.append(f"flag {flag!r} is consumed by beat index {idx} "
                          f"but no action sets it (dangling consequence link)")
        elif produced[flag] >= idx:
            errors.append(f"flag {flag!r} is set at beat index "
                          f"{produced[flag]} but consumed at {idx}: "
                          f"consequences must be set before they land")
    for flag in produced:
        if flag not in consumed:
            errors.append(f"flag {flag!r} is set but never consumed "
                          f"(dangling consequence link)")
    missing = objectives - covered_objectives
    if missing:
        errors.append(f"objectives with no beat tagged: {sorted(missing)}")

    # Case cards: real beats, real sources.
    known = set(beat_ids)
    for card in pack.get("case_cards", []):
        if card.get("beat_id") not in known:
            errors.append(f"case card for unknown beat {card.get('beat_id')}")
        if not str(card.get("source_url", "")).startswith("https://"):
            errors.append(f"case card {card.get('beat_id')}: source_url "
                          f"must be https")
        if len(card.get("text", "")) < 100:
            errors.append(f"case card {card.get('beat_id')}: text too short "
                          f"to be a factual summary")

    # Paths through the conditional beats: default path plus one path per
    # flag. On every path the benign share must sit in the design band and
    # the evidence budget must bind while key tells stay affordable.
    flags = sorted(consumed)
    paths = [None] + flags
    budget = pack.get("budget_minutes", 0)
    for path_flag in paths:
        truths, total_cost, key_cost, min_cost = [], 0, 0, 0
        for beat in beats:
            views = dict()
            for when_flag, view in beat_views(beat):
                views[when_flag] = view
            view = views.get(path_flag) or views.get(None)
            if view is None:
                errors.append(f"{beat['id']}: no variant for path "
                              f"{path_flag}")
                continue
            truths.append(view["truth"])
            costs = [e["cost_minutes"] for e in view["evidence"]]
            total_cost += sum(costs)
            if costs:
                top = max(view["evidence"],
                          key=lambda e: e["diagnostic_value"])
                key_cost += top["cost_minutes"]
                min_cost += min(costs)
        judged = [t for t in truths if t in ("attack", "benign")]
        if judged:
            share = judged.count("benign") / len(judged)
            if not (0.30 <= share <= 0.55):
                errors.append(f"path {path_flag}: benign share "
                              f"{share:.0%} outside the 30-55% band")
        if total_cost <= budget:
            errors.append(f"path {path_flag}: total evidence cost "
                          f"{total_cost} does not exceed budget {budget}; "
                          f"triage would not bind")
        if key_cost > budget:
            errors.append(f"path {path_flag}: key tells cost {key_cost}, "
                          f"over budget {budget}; a disciplined player "
                          f"could not afford the decisive evidence")
        if min_cost > budget:
            errors.append(f"path {path_flag}: cheapest look per beat "
                          f"totals {min_cost}, over budget {budget}; the "
                          f"engine's reserve could not guarantee every "
                          f"alert gets looked at")

    for key in ("best", "defensible", "harmful"):
        if not pack.get("playbook_prefill", {}).get(key):
            errors.append(f"playbook_prefill missing {key}")

    for s in strings(pack):
        if "<" in s or ">" in s:
            errors.append("ASCII angle bracket found in pack text")
            break
    return errors


def main(argv):
    if len(argv) > 1:
        targets = [Path(a) for a in argv[1:]]
    else:
        here = Path(__file__).resolve().parent
        candidates = list(here.glob("*.json")) + \
            list((here.parent / "packs").glob("*.json"))
        targets = candidates
    if not targets:
        print("FAIL: no pack files found")
        return 1
    ok = True
    for t in targets:
        errs = validate(t)
        if errs:
            ok = False
            print(f"FAIL {t}:")
            for e in errs:
                print("  -", e)
        else:
            print(f"PASS {t}")
    print("VALIDATE_PACKS:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
