// The story server's endpoints (backend/agent/server.py). The server serves this page, so the
// paths are relative.

const TIMEOUT_MS = 120_000;     // the agent can take a while

async function post(path, body, timeout = TIMEOUT_MS) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(timeout),
  });
  if (!response.ok) {
    const error = new Error(`${path} answered ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

/** The case and the first clue. */
export const start = settings => post("/story/start", settings, 205_000);

/** At an object: the scene and the question to investigate. */
export const arrive = (session, object, isLast) => post("/story/arrive", { session, object, is_last: isLast });

/** Check a guess or reveal the answer after a hint. */
export const answer = (session, object, choice) => post("/story/answer", { session, object, choice });

export const hint = (session, object) => post("/story/hint", { session, object });

/** The clue for the lead the visitor picked. */
export const clue = (session, object) => post("/story/clue", { session, object });

/** Read the ending after the last stop. */
export const end = session => post("/story/end", { session });

/** The guide: a session, the greeting and first suggestions. */
export const guideStart = ({ interest }) => post("/guide/start", { interest });

/** Something the visitor says, or the object they are at (or both). */
export const guideMessage = (session, { text, at }) => post("/guide/message", { session, text, at });

/** Objects on display matching a name or inventory number. */
export const find = query => post("/object/find", { query });

/** A photo (as a data: URL) -> what it shows, and the objects that match it. */
export const photo = image => post("/object/photo", { image });
