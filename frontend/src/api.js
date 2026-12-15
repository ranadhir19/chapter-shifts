// Thin GraphQL client — plain fetch, no library. The backend schema
// is the one in backend/app/main.py; queries mirror tests/playthrough.py.

async function gql(query) {
  const resp = await fetch("/graphql", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  const body = await resp.json();
  if (body.errors) {
    throw new Error(body.errors.map((e) => e.message).join("; "));
  }
  return body.data;
}

export const fetchPacks = () =>
  gql(`{ packs { packId title topicCode topicTitle briefing
    budgetMinutes beatCount } }`).then((d) => d.packs);

const SHIFT_FIELDS = `id packId budgetTotal budgetSpent budgetRemaining
  complete beats { id time kind status title alertText originNote truth
  canDecide chosenActionId outcomeNote
  evidence { id label costMinutes diagnosticValue opened content }
  actions { id label } }`;

export const startShift = (packId) =>
  gql(`mutation { startShift(packId: "${packId}") { ${SHIFT_FIELDS} } }`)
    .then((d) => d.startShift);

export const fetchShift = (shiftId) =>
  gql(`{ shift(shiftId: "${shiftId}") { ${SHIFT_FIELDS} } }`)
    .then((d) => d.shift);

export const openEvidence = (shiftId, beatId, evidenceId) =>
  gql(`mutation { openEvidence(shiftId: "${shiftId}", beatId: "${beatId}",
    evidenceId: "${evidenceId}") { ${SHIFT_FIELDS} } }`)
    .then((d) => d.openEvidence);

export const decide = (shiftId, beatId, actionId) =>
  gql(`mutation { decide(shiftId: "${shiftId}", beatId: "${beatId}",
    actionId: "${actionId}") { ${SHIFT_FIELDS} } }`)
    .then((d) => d.decide);

export const fetchDebrief = (shiftId) =>
  gql(`{ debrief(shiftId: "${shiftId}") {
    scores { evidenceDiscipline decisionQuality discrimination
      attacksTotal attacksCaught benignTotal benignPassed falseAlarms
      budgetSpent budgetTotal }
    discriminationReadout playbookPrefill
    timeline { beatId time title truth evidenceOpened actionLabel
      actionGrade decisionScore evidenceDiscipline actionNote concept
      originNote
      missedTell { label whyItMatters }
      lessonRef { part segment label videoUrl timestamp } }
    reportCard { objectiveId objectiveText verdict decisionMean
      evidenceDiscipline }
    caseCards { beatId title text sourceLabel sourceUrl } } }`)
    .then((d) => d.debrief);
