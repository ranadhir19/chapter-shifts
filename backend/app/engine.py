"""Chapter Shifts game engine.

Pure game logic, no web framework: pack loading, shift state, the
evidence-before-decision lock, the investigation budget, consequence
flags that resolve conditional beats, and the three-component scoring
(evidence discipline, discrimination, decision quality) plus the
per-objective report card. The web layer (main.py) is a thin shell
over this module, which is what the playthrough tests drive.
"""
import json
import uuid
from pathlib import Path


class GameError(Exception):
    pass


def load_pack(path):
    pack = json.loads(Path(path).read_text(encoding="utf-8"))
    if pack.get("schema_version") != 1:
        raise GameError(f"unsupported pack schema_version in {path}")
    return pack


def beat_views(pack):
    """Static helper mirroring the validator: yields (beat, when_flag,
    view) for every variant of every beat."""
    for beat in pack["beats"]:
        if beat.get("conditional"):
            for variant in beat["variants"]:
                yield beat, variant.get("when_flag"), variant
        else:
            yield beat, None, beat


class Shift:
    def __init__(self, pack):
        self.pack = pack
        self.id = uuid.uuid4().hex[:12]
        self.budget_spent = 0
        self.opened = {}       # beat_id -> [evidence_id, ...] in open order
        self.decisions = {}    # beat_id -> action_id
        self.flags = set()
        self.resolved = {}     # conditional beat_id -> variant dict

    # -- beat resolution -------------------------------------------------
    def _resolve(self, beat):
        """Return the playable view of a beat, resolving a conditional
        beat's variant from the flags set so far. Resolution is cached
        the first time the beat becomes reachable, so later flags cannot
        rewrite history."""
        if not beat.get("conditional"):
            return beat
        if beat["id"] in self.resolved:
            return self.resolved[beat["id"]]
        chosen = None
        for variant in beat["variants"]:
            flag = variant.get("when_flag")
            if flag and flag in self.flags:
                chosen = variant
                break
        if chosen is None:
            for variant in beat["variants"]:
                if not variant.get("when_flag"):
                    chosen = variant
                    break
        if chosen is None:
            raise GameError(f"beat {beat['id']} has no usable variant")
        merged = dict(chosen)
        merged["id"] = beat["id"]
        merged["time"] = beat["time"]
        merged["kind"] = beat["kind"]
        self.resolved[beat["id"]] = merged
        return merged

    def views(self):
        """Playable views in queue order. A conditional beat resolves
        only once every earlier beat is decided, so a consequence can
        never be peeked at before the decision that causes it."""
        out = []
        blocked = False
        for beat in self.pack["beats"]:
            if blocked:
                out.append(None)
                continue
            view = self._resolve(beat)
            out.append(view)
            if beat["id"] not in self.decisions:
                blocked = True
        return out

    def _view_for(self, beat_id):
        for beat in self.pack["beats"]:
            if beat["id"] == beat_id:
                return self._resolve(beat)
        raise GameError(f"unknown beat {beat_id}")

    # -- moves ------------------------------------------------------------
    def _current_beat_id(self):
        for beat in self.pack["beats"]:
            if beat["id"] not in self.decisions:
                return beat["id"]
        return None

    @staticmethod
    def _min_evidence_cost(beat):
        """Cheapest single look on a beat; for a conditional beat, the
        most expensive of its variants' cheapest looks, so the reserve
        holds whichever way the consequence falls."""
        if beat.get("conditional"):
            return max(min(e["cost_minutes"] for e in v["evidence"])
                       for v in beat["variants"])
        return min(e["cost_minutes"] for e in beat["evidence"])

    def _reserve_after(self, beat_id):
        """Minutes that must remain unspent so every later alert can
        still be looked at before it is decided. The budget binds, but
        it can never strand the shift: there is always enough left to
        open one piece of evidence on each alert still in the queue."""
        reserve = 0
        seen = False
        for beat in self.pack["beats"]:
            if beat["id"] == beat_id:
                seen = True
                continue
            if seen and beat["id"] not in self.decisions:
                reserve += self._min_evidence_cost(beat)
        return reserve

    def open_evidence(self, beat_id, evidence_id):
        if beat_id in self.decisions:
            raise GameError("that alert is already decided; its evidence "
                            "tray is closed")
        if beat_id != self._current_beat_id():
            raise GameError("work the queue in order: finish the alert "
                            "at the top before opening this one")
        view = self._view_for(beat_id)
        opened = self.opened.setdefault(beat_id, [])
        if evidence_id in opened:
            return  # idempotent: re-opening costs nothing twice
        for ev in view["evidence"]:
            if ev["id"] == evidence_id:
                cost = ev["cost_minutes"]
                remaining = self.pack["budget_minutes"] - self.budget_spent
                if cost > remaining:
                    raise GameError(
                        "not enough shift minutes left to open that "
                        "evidence; decide with what you have")
                if remaining - cost < self._reserve_after(beat_id):
                    raise GameError(
                        "opening that would leave too few minutes to "
                        "look at the alerts still in the queue; the desk "
                        "keeps enough in reserve to check something on "
                        "every alert before deciding it")
                self.budget_spent += cost
                opened.append(evidence_id)
                return
        raise GameError(f"unknown evidence {evidence_id} on {beat_id}")

    def decide(self, beat_id, action_id):
        if beat_id in self.decisions:
            raise GameError("that alert is already decided")
        if beat_id != self._current_beat_id():
            raise GameError("work the queue in order: finish the alert "
                            "at the top before deciding this one")
        if not self.opened.get(beat_id):
            raise GameError("decisions are locked until at least one "
                            "piece of evidence has been opened")
        view = self._view_for(beat_id)
        for act in view["actions"]:
            if act["id"] == action_id:
                self.decisions[beat_id] = action_id
                if act.get("sets_flag"):
                    self.flags.add(act["sets_flag"])
                return act
        raise GameError(f"unknown action {action_id} on {beat_id}")

    @property
    def complete(self):
        return all(b["id"] in self.decisions for b in self.pack["beats"])

    # -- state view ---------------------------------------------------------
    def state(self):
        beats = []
        for beat, view in zip(self.pack["beats"], self.views()):
            if view is None:
                beats.append({
                    "id": beat["id"], "time": beat["time"],
                    "kind": beat["kind"], "status": "queued",
                    "title": "Incoming alert", "alert_text": None,
                    "origin_note": None, "truth": None,
                    "evidence": [], "actions": [], "can_decide": False,
                    "chosen_action_id": None, "outcome_note": None,
                })
                continue
            decided = beat["id"] in self.decisions
            opened = self.opened.get(beat["id"], [])
            evidence = []
            for ev in view["evidence"]:
                is_open = ev["id"] in opened
                evidence.append({
                    "id": ev["id"], "label": ev["label"],
                    "cost_minutes": ev["cost_minutes"],
                    "diagnostic_value": ev["diagnostic_value"],
                    "opened": is_open,
                    "content": ev["content"] if is_open else None,
                })
            actions = []
            outcome_note = None
            for act in view["actions"]:
                actions.append({"id": act["id"], "label": act["label"]})
                if decided and self.decisions[beat["id"]] == act["id"]:
                    outcome_note = act["debrief_note"]
            beats.append({
                "id": beat["id"], "time": view["time"],
                "kind": view["kind"],
                "status": "decided" if decided else "open",
                "title": view["title"], "alert_text": view["alert_text"],
                "origin_note": view.get("origin_note"),
                "truth": view["truth"] if decided else None,
                "evidence": evidence, "actions": actions,
                "can_decide": bool(opened) and not decided,
                "chosen_action_id": self.decisions.get(beat["id"]),
                "outcome_note": outcome_note,
            })
        return {
            "id": self.id, "pack_id": self.pack["pack_id"],
            "title": self.pack["title"],
            "budget_total": self.pack["budget_minutes"],
            "budget_spent": self.budget_spent,
            "budget_remaining": self.pack["budget_minutes"]
            - self.budget_spent,
            "complete": self.complete,
            "beats": beats,
        }

    # -- debrief ------------------------------------------------------------
    def debrief(self):
        if not self.complete:
            raise GameError("the debrief opens when the shift is complete")
        timeline = []
        total_weight = opened_weight = 0
        decision_scores = []
        attacks = hits = benign = false_alarms = clean_passes = 0
        per_objective = {}
        policy_grade = None
        for beat in self.pack["beats"]:
            view = self._resolve(beat)
            action_id = self.decisions[beat["id"]]
            action = next(a for a in view["actions"]
                          if a["id"] == action_id)
            opened_ids = self.opened.get(beat["id"], [])
            opened_evs = [e for e in view["evidence"]
                          if e["id"] in opened_ids]
            w_total = sum(e["diagnostic_value"] for e in view["evidence"])
            w_open = sum(e["diagnostic_value"] for e in opened_evs)
            total_weight += w_total
            opened_weight += w_open
            decision_scores.append(action["score"])
            missed = [e for e in view["evidence"]
                      if e["id"] not in opened_ids]
            missed_tell = None
            if missed:
                top = max(missed, key=lambda e: e["diagnostic_value"])
                missed_tell = {"label": top["label"],
                               "why_it_matters": top["why_it_matters"]}
            truth = view["truth"]
            if truth == "attack":
                attacks += 1
                if action["score"] >= 0.5:
                    hits += 1
            elif truth == "benign":
                benign += 1
                if action["score"] == 0.0:
                    false_alarms += 1
                else:
                    clean_passes += 1
            if view["kind"] == "decision":
                policy_grade = action["grade"]
            for obj in view["objectives"]:
                slot = per_objective.setdefault(
                    obj, {"scores": [], "w_open": 0, "w_total": 0})
                slot["scores"].append(action["score"])
                slot["w_open"] += w_open
                slot["w_total"] += w_total
            timeline.append({
                "beat_id": beat["id"], "time": view["time"],
                "title": view["title"], "truth": truth,
                "evidence_opened": [e["label"] for e in opened_evs],
                "action_label": action["label"],
                "action_grade": action["grade"],
                "decision_score": action["score"],
                "evidence_discipline": (w_open / w_total) if w_total
                else 1.0,
                "action_note": action["debrief_note"],
                "concept": view["debrief_concept"],
                "missed_tell": missed_tell,
                "lesson_ref": view["lesson_ref"],
                "origin_note": view.get("origin_note"),
            })
        judged = attacks + benign
        discrimination = ((hits + clean_passes) / judged) if judged else 1.0
        report_card = []
        objective_text = {o["id"]: o["text"]
                          for o in self.pack["objectives"]}
        for obj_id in sorted(per_objective):
            slot = per_objective[obj_id]
            mean = sum(slot["scores"]) / len(slot["scores"])
            verdict = ("Met" if mean >= 0.85 else
                       "Developing" if mean >= 0.45 else "Not yet")
            report_card.append({
                "objective_id": obj_id,
                "objective_text": objective_text[obj_id],
                "verdict": verdict,
                "decision_mean": mean,
                "evidence_discipline": (slot["w_open"] / slot["w_total"])
                if slot["w_total"] else 1.0,
            })
        cards = []
        by_beat = {c["beat_id"]: c for c in self.pack["case_cards"]}
        for entry in timeline:
            if entry["beat_id"] in by_beat:
                cards.append(by_beat[entry["beat_id"]])
        prefill = None
        if policy_grade:
            prefill = self.pack["playbook_prefill"][policy_grade]
        return {
            "pack_id": self.pack["pack_id"],
            "title": self.pack["title"],
            "scores": {
                "evidence_discipline": (opened_weight / total_weight)
                if total_weight else 1.0,
                "decision_quality": (sum(decision_scores)
                                     / len(decision_scores))
                if decision_scores else 0.0,
                "discrimination": discrimination,
                "attacks_total": attacks, "attacks_caught": hits,
                "benign_total": benign, "benign_passed": clean_passes,
                "false_alarms": false_alarms,
                "budget_spent": self.budget_spent,
                "budget_total": self.pack["budget_minutes"],
            },
            "discrimination_readout":
                f"You caught {hits} of {attacks} real attacks, and let "
                f"{clean_passes} of {benign} ordinary events pass "
                f"cleanly. False alarms raised: {false_alarms}.",
            "timeline": timeline,
            "report_card": report_card,
            "case_cards": cards,
            "playbook_prefill": prefill,
        }
