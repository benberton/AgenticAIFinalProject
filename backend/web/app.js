// The StoryAgent web app: the state, what each button does, and rendering. The steps:
//   welcome -> setup -> story (briefing, find, at the object) -> end
//
//   app.js        state and actions (this file)
//   views.js      the screens, as markup
//   floorplan.js  the floor plan drawing
//   api.js        the story server's endpoints
//   util.js       escaping and small helpers

import * as api from "./api.js";
import * as views from "./views.js";
import { objectCount } from "./views.js";

const app = document.getElementById("app");
const sheet = document.getElementById("sheet");
const viewer = document.getElementById("viewer");

const FAILED = "The story server didn't answer. Check that it's running, then try again.";

function freshState(prefs = { mode: "guide", length: "short", age: "adult", interest: "" }) {
  return {
    screen: "welcome",          // welcome | setup | story | end | guide
    step: null,                 // {kind: loading | failed | briefing | find | at, ...}
    prefs,
    session: null,
    theCase: null,
    plan: null,
    firstClue: null,
    clue: null,                 // the clue being followed
    notes: [],                  // [{object, evidence}] for each object found
    visited: new Set(),         // rooms the visitor found an object in
    guessed: null,              // the option the visitor picked at this object
    unlocked: false,            // evidence shown (after a guess, or skipped)
    ending: null,
    rating: 0,
    retry: null,
    run: 0,                     // counts server calls, so a late answer to an old one is dropped
    guide: {
      session: null, plan: null, photoAvailable: false,
      messages: [],             // {kind: you | guide | pending | failed | pick, ...}
      lastAnswer: -1,           // index of the newest guide answer (its buttons stay active)
      seen: 0, interests: [], room: null, busy: false, retry: null, nexts: {},
    },
  };
}

let state = freshState();

// ---------------------------------------------------------------- the guide

/**
 * Sends something to the guide and shows its answer. `you` is what the visitor's bubble says.
 * As with the story, an answer that arrives after the visitor left is dropped.
 */
async function toGuide(request, you, waiting = "Thinking") {
  const g = state.guide;
  const mine = state;
  const again = () => toGuide(request, you, waiting);
  if (g.messages.at(-1)?.kind === "failed") g.messages.pop();
  if (you) g.messages.push({ kind: "you", text: you });
  g.messages.push({ kind: "pending", text: waiting });
  g.busy = true;
  renderGuide();
  let reply;
  try {
    reply = await request();
  } catch (error) {
    if (state !== mine) return;
    console.error(error);
    g.messages.pop();
    if (you) g.messages.pop();
    g.messages.push({ kind: "failed", text: "The guide didn't answer. Check that the server is running." });
    g.retry = again;
    g.busy = false;
    return renderGuide();
  }
  if (state !== mine) return;
  g.messages.pop();
  g.busy = false;
  if (reply.objects) {                          // photo matches: the visitor picks one
    g.messages.push({ kind: "pick", read: reply.read, objects: reply.objects, ask: reply.ask });
  } else {
    if (reply.session) {
      g.session = reply.session;
      g.plan = reply.exhibition;
      g.photoAvailable = reply.photo_available;
    }
    for (const n of [...reply.next, ...(reply.picks || [])]) g.nexts[n.id] = n;
    if (reply.at) { g.room = reply.at.room; g.atName = reply.at.name; state.visited.add(reply.at.room); }
    g.seen = reply.seen;
    g.interests = reply.interests;
    g.messages.push({ kind: "guide", reply });
    g.lastAnswer = g.messages.length - 1;
  }
  renderGuide();
}

function startGuide() {
  const { interest } = state.prefs;
  state = freshState(state.prefs);
  state.screen = "guide";
  toGuide(() => api.guideStart({ interest: interest.trim() }), null, "Getting ready");
}

function ask(text) {
  if (!text || !state.guide.session || state.guide.busy) return;
  toGuide(() => api.guideMessage(state.guide.session, { text }), text);
}

function atObject(id) {
  if (sheet.open) sheet.close();
  if (!state.guide.session || state.guide.busy) return;
  const name = state.guide.nexts[id]?.name;
  toGuide(() => api.guideMessage(state.guide.session, { at: id }), name ? `I'm at: ${name}` : "I'm looking at this one");
}

/** A photo from the camera, made smaller in the browser before it is sent. */
function sendPhoto(file) {
  if (!file || !state.guide.photoAvailable || state.guide.busy) return;
  toGuide(async () => api.photo(await shrink(file)), "Photo sent", "Looking at your photo");
}

async function shrink(file, longest = 1024) {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, longest / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85);
}

async function findByName(query) {
  openSheet("Find an object", views.findSheet(null, query));
  if (query) {
    const results = (await api.find(query).catch(() => ({ objects: [] }))).objects;
    if (sheet.open) openSheet("Find an object", views.findSheet(results, query));
  }
  sheet.querySelector("input[name=query]")?.focus();
}

/** Draws the conversation and brings the newest message into view, gliding like a chat. While the
 *  guide works, the question and the loading line sit just above the question box; the answer then
 *  reads from the visitor's question down. Photos load after the scroll and push it down, so it is
 *  brought back into view as each one arrives, unless the visitor has scrolled meanwhile. */
function renderGuide() {
  render();
  const newest = app.querySelector(".chat > :last-child");
  if (!newest) return;
  const max = () => document.documentElement.scrollHeight - innerHeight;
  const asked = newest.previousElementSibling;
  // Only what just arrived animates in: the question and its loading line, then the answer.
  if (newest.classList.contains("pending")) {
    if (asked?.classList.contains("you")) asked.classList.add("enter");
    newest.classList.add("enter", "later");
    return glide(max());
  }
  newest.classList.add("enter");
  const top = asked?.classList.contains("you") ? asked : newest;
  const place = () => Math.min(max(), scrollY + top.getBoundingClientRect().top - parseFloat(getComputedStyle(top).scrollMarginTop || 0));
  glide(place());
  let moved = false;
  const stop = () => { moved = true; };
  addEventListener("wheel", stop, { once: true, passive: true });
  addEventListener("touchmove", stop, { once: true, passive: true });
  for (const img of newest.querySelectorAll("img")) {
    if (!img.complete) img.addEventListener("load", () => moved || glide(place(), 0), { once: true });
  }
}

/** Scrolls to `y` over `ms`, easing out; a newer glide replaces one still running. */
let gliding = 0;
function glide(y, ms = 500) {
  const run = ++gliding;
  const from = scrollY;
  if (ms === 0 || matchMedia("(prefers-reduced-motion: reduce)").matches) return scrollTo(0, y);
  const start = performance.now();
  const step = now => {
    if (run !== gliding) return;
    const t = Math.min(1, (now - start) / ms);
    const ease = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;     // ease in and out
    scrollTo(0, from + (y - from) * ease);
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------------------------------------------------------------- server calls

/**
 * Shows a loading step while the story server works, then applies its answer. If the visitor
 * left the case or started another call meanwhile, the answer is dropped. On failure the
 * visitor gets a step to try again.
 */
async function call(message, again, request, apply) {
  const run = ++state.run;
  const mine = state;
  state.screen = state.screen === "end" ? "end" : "story";
  state.step = { kind: "loading", message };
  state.retry = again;
  render();
  try {
    const answer = await request();
    if (state !== mine || state.run !== run) return;
    apply(answer);
  } catch (error) {
    if (state !== mine || state.run !== run) return;
    console.error(error);
    state.step = { kind: "failed", message: FAILED };
  }
  render();
}

// ---------------------------------------------------------------- actions

function beginStory() {
  state = freshState(state.prefs);
  const { interest, age, mode } = state.prefs;
  call("Preparing your mission", beginStory,
    () => api.start({ interest: interest.trim(), age: age || "", count: objectCount(state), mode }),
    r => {
      state.session = r.session;
      state.theCase = { title: r.title, question: r.question, briefing: r.briefing };
      state.plan = r.exhibition;
      state.firstClue = r.clue;
      state.step = { kind: "briefing" };
    });
}

function showClue(clue) {
  state.clue = clue;
  state.step = { kind: "find", clue };
}

function foundIt() {
  const clue = state.clue;
  const isLast = state.notes.length + 1 >= objectCount(state);
  call("Opening the clue", foundIt,
    () => api.arrive(state.session, clue.object.id, isLast),
    visit => {
      if (clue.room) state.visited.add(clue.room);
      state.guessed = null;
      state.unlocked = false;
      state.step = { kind: "at", object: clue.object, visit };
    });
}

function follow(objectID) {
  call("Following the lead", () => follow(objectID),
    () => api.clue(state.session, objectID),
    r => showClue(r.clue));
}

function solve(feature) {
  call("Putting your clues together", () => solve(feature),
    () => api.end(state.session, feature),
    ending => {
      state.ending = ending;
      state.screen = "end";
    });
}

function goHome() {
  state = freshState();
  render();
}

/** What each data-action button does. `arg` is its data-arg. */
const ACTIONS = {
  setup: () => { state.screen = "setup"; render(); },
  home: goHome,
  leave: () => {
    const question = state.screen === "guide" ? "Leave the guide?" : "Leave the adventure? Your clues will be lost.";
    if (confirm(question)) goHome();
  },
  at: atObject,
  "ask-prompt": ask,
  way: id => openSheet("Next stop", views.waySheet(state, state.guide.nexts[id])),
  nexts: () => openSheet("Where to go next", views.nextsSheet(state.guide.messages[state.guide.lastAnswer].reply.next)),
  "guide-map": () => openSheet("Floor plan", views.guideMapSheet(state)),
  "guide-retry": () => state.guide.retry?.(),
  find: () => findByName(""),
  retry: () => state.retry?.(),
  suggest: word => {
    state.prefs.interest = word;
    document.getElementById("interest").value = word;
  },
  search: () => { showClue(state.firstClue); render(); },
  found: foundIt,
  follow,
  solve,
  guess: index => reveal(state.step, Number(index)),
  skip: () => reveal(state.step, null),
  rate: n => { state.rating = Number(n); render(); },
  map: () => openSheet("Floor plan", views.mapSheet(state)),
  notes: () => openSheet("Field notes", views.notesSheet(state)),
  expand: (url, button) => openViewer(url, button.querySelector("img")?.alt || "The whole object"),
};

function reveal(step, choice) {
  call("Checking the evidence", () => reveal(step, choice),
    () => api.answer(state.session, step.object.id, choice),
    result => {
      state.guessed = choice;
      state.unlocked = true;
      state.notes.push({ object: step.object, evidence: result.evidence });
      state.step = { ...step, visit: {
        ...step.visit,
        ...result,
        guess: { ...step.visit.guess, answer_index: result.answer_index },
      } };
    });
}

// ---------------------------------------------------------------- rendering

const SCREENS = { welcome: views.welcome, setup: views.setup, story: views.story, end: views.ending, guide: views.guide };
let shown = "";

function render() {
  app.innerHTML = SCREENS[state.screen](state);
  // A new screen or step starts at the top, with focus on its heading for screen readers.
  // Re-rendering the same step (a guess, a star) keeps the place.
  const step = state.step;
  const key = `${state.screen}/${step?.kind}/${step?.clue?.object.id ?? step?.object?.id ?? ""}`;
  if (key !== shown) {
    window.scrollTo(0, 0);
    if (shown) app.querySelector("h1")?.focus({ preventScroll: true });
    shown = key;
  }
}

function openSheet(title, body) {
  sheet.innerHTML = `<div class="sheethead"><h2>${title}</h2><button data-action="close-sheet">Done</button></div>
    <div class="sheetbody">${body}</div>`;
  sheet.showModal();
}

/** The whole photo, full screen. The url is one safeUrl already checked when the page was drawn. */
function openViewer(url, alt) {
  const img = viewer.querySelector("img");
  img.src = url;
  img.alt = alt;
  viewer.showModal();
}

// ---------------------------------------------------------------- events (attached once)

app.addEventListener("click", event => {
  const button = event.target.closest("[data-action]");
  if (button && !button.disabled) ACTIONS[button.dataset.action]?.(button.dataset.arg, button);
});

app.addEventListener("change", event => {
  if (event.target.matches("[data-photo]")) {
    sendPhoto(event.target.files[0]);
    event.target.value = "";
    return;
  }
  if (event.target.type !== "radio") return;
  state.prefs[event.target.name] = event.target.value;
  if (event.target.name === "mode") {
    render();
    app.querySelector(`input[name=mode][value=${state.prefs.mode}]`).focus();
  }
});

app.addEventListener("input", event => {
  if (event.target.id === "interest") state.prefs.interest = event.target.value;
});

app.addEventListener("submit", event => {
  event.preventDefault();
  if (event.target.dataset.form === "ask") return ask(event.target.elements.text.value.trim());
  if (state.prefs.mode === "guide") startGuide();
  else beginStory();
});

// Any tap closes the photo viewer; Escape closes it too (a dialog does that by itself).
viewer.addEventListener("click", () => viewer.close());

sheet.addEventListener("click", event => {
  // "Done", or a click on the backdrop outside the sheet
  if (event.target === sheet || event.target.closest("[data-action=close-sheet]")) return sheet.close();
  const button = event.target.closest("[data-action]");
  if (button && !button.disabled) ACTIONS[button.dataset.action]?.(button.dataset.arg, button);
});

sheet.addEventListener("submit", event => {
  event.preventDefault();
  if (event.target.dataset.form === "find") findByName(event.target.elements.query.value.trim());
});

render();
