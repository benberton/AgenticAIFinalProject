// The story server's endpoints (backend/agent/server.py). The server serves this page, so the
// paths are relative.

const TIMEOUT_MS = 120_000;     // the agent can take a while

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
export const start = ({ interest, age, count, mode }) => post("/story/start", { interest, age, count, mode });

/** At an object: the scene and the question to investigate. */
export const arrive = (session, object, isLast) => post("/story/arrive", { session, object, is_last: isLast });

/** Lock in a choice (or ask to see the clue) and reveal the evidence and next leads. */
export const answer = (session, object, choice) => post("/story/answer", { session, object, choice });

/** The clue for the lead the visitor picked. */
export const clue = (session, object) => post("/story/clue", { session, object });

/** The solution, a question to keep thinking about, and what to see next. */
export const end = (session, feature) => post("/story/end", { session, feature });

/** The guide: a session, the greeting and first suggestions. */
export const guideStart = ({ age, interest }) => post("/guide/start", { age, interest });

/** Something the visitor says, or the object they are at (or both). */
export const guideMessage = (session, { text, at }) => post("/guide/message", { session, text, at });

/** Objects on display matching a name or inventory number. */
export const find = query => post("/object/find", { query });

/** A photo (as a data: URL) -> what it shows, and the objects that match it. */
export const photo = image => post("/object/photo", { image });
