# Chapter Shifts

One chapter, one shift at the security desk. Chapter Shifts is the
chapter-game companion for the **AI and Cybersecurity for Beginners**
course on *The Architect's AI Workshop* (YouTube). The lessons teach the
concepts; the shift is where learners find out whether they can use
them at 9 a.m. on a Tuesday.

The pilot chapter game is **CSB 1.02 — Passwords, passkeys and MFA in
the AI era**, played as "Tuesday at the Desk": a ten-alert shift at
Bramble & Hart LLP, a fictional 40-person firm of chartered
accountants.

## How a shift plays

1. A one-minute briefing restates the chapter as today's threat picture.
2. Alerts arrive in a queue. Roughly four in ten are ordinary life, not
   attacks — telling them apart is the skill being trained.
3. Every alert has an evidence tray (auth logs, headers, certificate
   panels, chat messages). Opening evidence costs minutes from a fixed
   investigation budget. The budget always keeps enough in reserve for
   one look at every later alert, so a shift can never be soft-locked.
4. Decisions stay locked until at least one piece of evidence is open.
5. Calls are graded — best, defensible, harmful — and a harmful call
   can seed a later alert rather than ending the game.
6. The debrief replays every decision against the evidence that was on
   the tray at the time, names the tell that was never opened, attaches
   a factual real-world case card with its source, links back to the
   exact lesson segments, and ends with a per-objective report card.

## Scoring

Three components, always reported separately, never averaged:

- **Evidence discipline** — decisive evidence opened before deciding,
  weighted by diagnostic value.
- **Discrimination** — attacks caught *and* benign events passed
  cleanly. Blocking everything scores badly, by design.
- **Decision quality** — best 1.0, defensible 0.5, harmful 0.

Speed, streaks and combos are never scored. There are no accounts and
no leaderboard; progress lives in the browser.

## Layout

- `backend/` — FastAPI service. `app/engine.py` is the framework-free
  game engine (state machine, budget reserve, scoring, debrief
  assembly); `app/main.py` exposes it over GraphQL at `/graphql` and
  serves the built frontend.
- `frontend/` — React (Vite). Screens: chapter list and briefing, the
  desk (queue, budget bar, evidence tray, locked decision panel), and
  the debrief.
- `packs/` — scenario packs as JSON data. The engine renders any
  conforming pack; a new chapter is a new pack file, never new code.
  The canonical home of course packs is the course companion repo
  (`ai-cybersecurity-beginners-course`, folder `games/`); `packs/`
  here carries the working copy the service loads.
- `tools/validate_packs.py` — the pack validator (schema, objective
  tagging and coverage, grade/score consistency, consequence-link
  integrity, benign share on every consequence path, budget
  feasibility). It also ships in the course repo's `games/` folder.
- `tests/playthrough.py` — end-to-end verification against a running
  server: the decision lock, the best path, the block-everything path,
  the seeded-consequence path, the budget reserve, the debrief gate.

## Run it locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..
.venv/bin/uvicorn backend.app.main:app --port 8791
# open http://127.0.0.1:8791
```

## Verify

```bash
python3 validate.py                 # packs + compile checks
python3 tests/playthrough.py        # against the running server
```

## Deploy

`render.yaml` is a Render blueprint for a single web service (build:
backend install + frontend build; start: uvicorn). Free plan is fine
for the pilot.

## Content rules

All scenario content is original fiction — invented firm, people and
specimens. Real breaches appear only as short factual debrief cards
with sources. Attacks are presented to recognition depth, defensively,
per the course's safety posture.
