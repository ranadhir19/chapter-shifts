import { useEffect, useState } from "react";
import {
  fetchPacks, startShift, fetchShift, openEvidence, decide, fetchDebrief,
} from "./api";

const pct = (x) => `${Math.round(x * 100)}%`;

function BudgetBar({ spent, total }) {
  const left = total - spent;
  return (
    <div className="budget">
      <div className="budget-label">
        Investigation budget: <strong>{left} min</strong> left of {total}
      </div>
      <div className="budget-track">
        <div className="budget-fill" style={{ width: pct(spent / total) }} />
      </div>
    </div>
  );
}

function Home({ packs, onStart, savedShift, onResume }) {
  return (
    <main className="home">
      <h1>Chapter Shifts</h1>
      <p className="tagline">
        One chapter, one shift at the security desk. The lessons teach the
        concepts; the shift is where you find out whether you can use them
        at 9 a.m. on a Tuesday.
      </p>
      {packs.map((p) => (
        <section key={p.packId} className="pack-card">
          <div className="pack-meta">
            {p.topicCode} — {p.topicTitle}
          </div>
          <h2>{p.title}</h2>
          <p className="briefing">{p.briefing}</p>
          <div className="pack-actions">
            <button className="primary" onClick={() => onStart(p.packId)}>
              Start the shift
            </button>
            {savedShift && (
              <button onClick={onResume}>Resume your shift</button>
            )}
            <span className="pack-facts">
              {p.beatCount} alerts · {p.budgetMinutes} investigation minutes
            </span>
          </div>
        </section>
      ))}
      <footer className="fineprint">
        A companion game for AI and Cybersecurity for Beginners on The
        Architect's AI Workshop. Every firm, person and message in the
        game is fictional; the real-world cards in the debrief are not.
      </footer>
    </main>
  );
}

function BeatPanel({ shift, beat, onOpen, onDecide, busy, error }) {
  const decided = beat.status === "decided";
  return (
    <section className="panel">
      <div className="panel-head">
        <span className="clock">{beat.time}</span>
        <h2>{beat.title}</h2>
        {decided && (
          <span className={`truth truth-${beat.truth}`}>{beat.truth}</span>
        )}
      </div>
      {beat.originNote && <div className="origin">{beat.originNote}</div>}
      <p className="alert-text">{beat.alertText}</p>

      <h3>Evidence tray</h3>
      <p className="hint">
        Looking costs minutes from the budget. Decisions stay locked until
        you have opened at least one piece of evidence.
      </p>
      <div className="evidence-list">
        {beat.evidence.map((ev) => (
          <div key={ev.id} className={`evidence ${ev.opened ? "opened" : ""}`}>
            <button
              disabled={ev.opened || decided || busy}
              onClick={() => onOpen(beat.id, ev.id)}
            >
              {ev.opened ? "Opened" : `Open · ${ev.costMinutes} min`} —{" "}
              {ev.label}
            </button>
            {ev.opened && <pre className="evidence-body">{ev.content}</pre>}
          </div>
        ))}
      </div>

      <h3>Your call</h3>
      {!beat.canDecide && !decided && (
        <p className="hint locked">
          Locked. Open at least one piece of evidence first — the desk does
          not decide from headlines.
        </p>
      )}
      <div className="actions">
        {beat.actions.map((a) => (
          <button
            key={a.id}
            className={beat.chosenActionId === a.id ? "chosen" : ""}
            disabled={!beat.canDecide || busy}
            onClick={() => onDecide(beat.id, a.id)}
          >
            {a.label}
          </button>
        ))}
      </div>
      {error && <div className="error">{error}</div>}
      {decided && beat.outcomeNote && (
        <div className="outcome">
          <strong>What happened:</strong> {beat.outcomeNote}
        </div>
      )}
    </section>
  );
}

function Desk({ shift, onOpen, onDecide, busy, error, onDebrief, onQuit }) {
  const current = shift.beats.find((b) => b.status === "open");
  const shown = current || shift.beats[shift.beats.length - 1];
  return (
    <main className="desk">
      <header className="desk-head">
        <div>
          <h1>{shift.title}</h1>
          <div className="firm">Bramble &amp; Hart LLP — the security desk</div>
        </div>
        <BudgetBar spent={shift.budgetSpent} total={shift.budgetTotal} />
      </header>
      <div className="desk-body">
        <aside className="queue">
          {shift.beats.map((b) => (
            <div key={b.id} className={`queue-item ${b.status}`}>
              <span className="q-time">{b.time}</span>
              <span className="q-title">{b.title}</span>
              <span className="q-status">
                {b.status === "decided" ? "decided" : b.status}
              </span>
            </div>
          ))}
          <button className="quit" onClick={onQuit}>
            Leave the desk (progress is saved on this device)
          </button>
        </aside>
        {shift.complete ? (
          <section className="panel shift-done">
            <h2>Shift complete</h2>
            <p>
              The queue is empty. Now the part where the learning happens:
              the debrief replays every call you made against the evidence
              that was on the tray when you made it.
            </p>
            <button className="primary" onClick={onDebrief}>
              Read the debrief
            </button>
          </section>
        ) : (
          <BeatPanel
            shift={shift}
            beat={shown}
            onOpen={onOpen}
            onDecide={onDecide}
            busy={busy}
            error={error}
          />
        )}
      </div>
    </main>
  );
}

function ScoreBar({ label, value, note }) {
  return (
    <div className="score">
      <div className="score-head">
        <span>{label}</span>
        <strong>{pct(value)}</strong>
      </div>
      <div className="budget-track">
        <div className="budget-fill" style={{ width: pct(value) }} />
      </div>
      <p className="hint">{note}</p>
    </div>
  );
}

function Debrief({ data, onHome }) {
  const s = data.scores;
  const [copied, setCopied] = useState(false);
  return (
    <main className="debrief">
      <h1>Debrief — {data.title}</h1>
      <p className="tagline">
        Three separate scores. They are never averaged into one number,
        because they are three different skills.
      </p>
      <section className="scores">
        <ScoreBar
          label="Evidence discipline"
          value={s.evidenceDiscipline}
          note="How much of the decisive evidence you opened before deciding, weighted by how much it was worth."
        />
        <ScoreBar
          label="Decision quality"
          value={s.decisionQuality}
          note="Best call full marks, defensible call half, harmful call none — averaged over the shift."
        />
        <ScoreBar
          label="Discrimination"
          value={s.discrimination}
          note="Attacks caught and ordinary events passed cleanly. Blocking everything scores badly here, by design."
        />
      </section>
      <p className="readout">{data.discriminationReadout}</p>
      <p className="hint">
        Investigation budget used: {s.budgetSpent} of {s.budgetTotal}{" "}
        minutes.
      </p>

      <h2>The replay</h2>
      {data.timeline.map((t) => (
        <article key={t.beatId} className="replay-item">
          <div className="panel-head">
            <span className="clock">{t.time}</span>
            <h3>{t.title}</h3>
            <span className={`truth truth-${t.truth}`}>{t.truth}</span>
            <span className={`grade grade-${t.actionGrade}`}>
              {t.actionGrade}
            </span>
          </div>
          {t.originNote && <div className="origin">{t.originNote}</div>}
          <p>
            <strong>You looked at:</strong>{" "}
            {t.evidenceOpened.length
              ? t.evidenceOpened.join("; ")
              : "nothing"}
            .
          </p>
          <p>
            <strong>You decided:</strong> {t.actionLabel}
          </p>
          <p>{t.actionNote}</p>
          <p className="concept">
            <strong>The concept:</strong> {t.concept}
          </p>
          {t.missedTell && (
            <div className="missed">
              <strong>The tell you did not open — {t.missedTell.label}:</strong>{" "}
              {t.missedTell.whyItMatters}
            </div>
          )}
          <p className="lesson-ref">
            Revisit it in the lesson: {t.lessonRef.label} ({t.lessonRef.part}
            , {t.lessonRef.segment})
            {t.lessonRef.videoUrl ? (
              <>
                {" "}— <a href={t.lessonRef.videoUrl}>watch</a>
                {t.lessonRef.timestamp ? ` from ${t.lessonRef.timestamp}` : ""}
              </>
            ) : (
              " — video in production; the exercise is in the course repo."
            )}
          </p>
        </article>
      ))}

      <h2>In the real world</h2>
      {data.caseCards.map((c) => (
        <article key={c.beatId} className="case-card">
          <h3>{c.title}</h3>
          <p>{c.text}</p>
          <p className="source">
            Source: <a href={c.sourceUrl}>{c.sourceLabel}</a>
          </p>
        </article>
      ))}

      <h2>Your report card</h2>
      <table className="report-card">
        <thead>
          <tr>
            <th>Chapter objective</th>
            <th>Verdict</th>
            <th>Decisions</th>
            <th>Evidence</th>
          </tr>
        </thead>
        <tbody>
          {data.reportCard.map((r) => (
            <tr key={r.objectiveId}>
              <td>{r.objectiveText}</td>
              <td>
                <span className={`verdict v-${r.verdict.replace(" ", "-")}`}>
                  {r.verdict}
                </span>
              </td>
              <td>{pct(r.decisionMean)}</td>
              <td>{pct(r.evidenceDiscipline)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {data.playbookPrefill && (
        <>
          <h2>Your playbook, started</h2>
          <p className="hint">
            The chapter's tutorial exercise asks for the account-security
            section of your personal playbook. Your policy decision at
            16:50 drafted it — copy it into the exercise file in the course
            repo and finish it in your own words.
          </p>
          <textarea readOnly rows={9} value={data.playbookPrefill} />
          <button
            onClick={() => {
              navigator.clipboard.writeText(data.playbookPrefill);
              setCopied(true);
            }}
          >
            {copied ? "Copied" : "Copy the draft"}
          </button>
        </>
      )}
      <div className="debrief-foot">
        <button className="primary" onClick={onHome}>
          Back to the chapter list
        </button>
      </div>
    </main>
  );
}

export default function App() {
  const [packs, setPacks] = useState([]);
  const [shift, setShift] = useState(null);
  const [debrief, setDebrief] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [savedShiftId, setSavedShiftId] = useState(
    () => localStorage.getItem("cs_shift_csb-1.02")
  );

  useEffect(() => {
    fetchPacks().then(setPacks).catch((e) => setError(e.message));
  }, []);

  const run = async (fn) => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleStart = (packId) =>
    run(async () => {
      const s = await startShift(packId);
      localStorage.setItem(`cs_shift_${packId}`, s.id);
      setSavedShiftId(s.id);
      setShift(s);
    });

  const handleResume = () =>
    run(async () => {
      const s = await fetchShift(savedShiftId);
      setShift(s);
    });

  const handleOpen = (beatId, evId) =>
    run(async () => setShift(await openEvidence(shift.id, beatId, evId)));

  const handleDecide = (beatId, actionId) =>
    run(async () => {
      const s = await decide(shift.id, beatId, actionId);
      setShift(s);
      if (s.complete) {
        localStorage.setItem("cs_completed_csb-1.02",
          new Date().toISOString());
      }
    });

  const handleDebrief = () =>
    run(async () => setDebrief(await fetchDebrief(shift.id)));

  if (debrief) {
    return (
      <Debrief
        data={debrief}
        onHome={() => {
          setDebrief(null);
          setShift(null);
        }}
      />
    );
  }
  if (shift) {
    return (
      <Desk
        shift={shift}
        onOpen={handleOpen}
        onDecide={handleDecide}
        busy={busy}
        error={error}
        onDebrief={handleDebrief}
        onQuit={() => setShift(null)}
      />
    );
  }
  return (
    <Home
      packs={packs}
      onStart={handleStart}
      savedShift={savedShiftId}
      onResume={handleResume}
    />
  );
}
