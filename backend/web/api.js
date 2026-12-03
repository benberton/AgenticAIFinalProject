// The story server's endpoints (backend/agent/server.py). The server serves this page, so the
// paths are relative.

const TIMEOUT_MS = 120_000;     // the agent can take a while, as in the iPhone app

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`${path} answered ${response.status}`);
  return response.json();
}

/** The case and the first clue. */
export const start = ({ interest, age, count }) => post("/story/start", { interest, age, count });

/** At an object: the guess, evidence, deduction and next leads. */
export const arrive = (session, object, isLast) => post("/story/arrive", { session, object, is_last: isLast });

/** The clue for the lead the visitor picked. */
export const clue = (session, object) => post("/story/clue", { session, object });

/** The solution, a question to keep thinking about, and what to see next. */
export const end = session => post("/story/end", { session });
