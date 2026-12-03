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

function freshState(prefs = { mode: "tour", length: "short", age: null, interest: "" }) {
  return {
    screen: "welcome",          // welcome | setup | story | end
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
  };
}

let state = freshState();
const tour = () => state.prefs.mode !== "case";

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
  call(tour() ? "Planning your tour" : "Writing your case", beginStory,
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
  call(tour() ? "Writing this stop" : "Opening the case file", foundIt,
    () => api.arrive(state.session, clue.object.id, isLast),
    visit => {
      if (clue.room) state.visited.add(clue.room);
      state.notes.push({ object: clue.object, evidence: visit.evidence });
      state.guessed = null;
      state.unlocked = !visit.guess;          // no guess: the evidence shows at once
      state.step = { kind: "at", object: clue.object, visit };
    });
}

function follow(objectID) {
  call(tour() ? "Finding the way" : "Following the lead", () => follow(objectID),
    () => api.clue(state.session, objectID),
    r => showClue(r.clue));
}

function solve() {
  call(tour() ? "Summing up your tour" : "Solving the case", solve,
    () => api.end(state.session),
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
  leave: () => { if (confirm(tour() ? "Leave this tour?" : "Leave this case? Your evidence will be lost.")) goHome(); },
  retry: () => state.retry?.(),
  suggest: word => {
    state.prefs.interest = word;
    document.getElementById("interest").value = word;
  },
  search: () => { showClue(state.firstClue); render(); },
  found: foundIt,
  follow,
  solve,
  guess: index => { state.guessed = Number(index); reveal(); },
  skip: () => reveal(),
  rate: n => { state.rating = Number(n); render(); },
  map: () => openSheet("Floor plan", views.mapSheet(state)),
  notes: () => openSheet(tour() ? "Tour notes" : "Case notes", views.notesSheet(state)),
  expand: (url, button) => openViewer(url, button.querySelector("img")?.alt || "The whole object"),
};

/** Shows the evidence, keeping the answered guess in view. */
function reveal() {
  state.unlocked = true;
  render();
  document.getElementById("guess")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------------------------------------------------------------- rendering

const SCREENS = { welcome: views.welcome, setup: views.setup, story: views.story, end: views.ending };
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
  if (event.target.type !== "radio") return;
  state.prefs[event.target.name] = event.target.value;
  if (event.target.name === "mode") {             // the labels below say "tour" or "case"
    render();
    app.querySelector(`input[name=mode][value=${state.prefs.mode}]`).focus();
  }
});

app.addEventListener("input", event => {
  if (event.target.id === "interest") state.prefs.interest = event.target.value;
});

app.addEventListener("submit", event => {
  event.preventDefault();
  beginStory();
});

// Any tap closes the photo viewer; Escape closes it too (a dialog does that by itself).
viewer.addEventListener("click", () => viewer.close());

sheet.addEventListener("click", event => {
  // "Done", or a click on the backdrop outside the sheet
  if (event.target === sheet || event.target.closest("[data-action=close-sheet]")) sheet.close();
});

render();
