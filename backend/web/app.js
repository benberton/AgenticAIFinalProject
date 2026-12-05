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
    unlocked: false,            // the puzzle is solved or the visitor revealed the answer
    ending: null,
    rating: 0,
    retry: null,
    run: 0,                     // counts server calls, so a late answer to an old one is dropped
    guide: {
      session: null, plan: null, photoAvailable: false,
      messages: [],             // {kind: you | guide | pending | failed | pick, ...}
      lastAnswer: -1,           // index of the newest guide answer (its buttons stay active)
      seen: 0, interests: [], room: null, busy: false, retry: null, nexts: {},
      focus: null, followUp: null,
    },
  };
}

let state = freshState();
let settings = null;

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
    g.messages.push({ kind: "pick", read: reply.read, objects: reply.objects });
  } else {
    if (reply.session) {
      g.session = reply.session;
      g.plan = reply.exhibition;
      g.photoAvailable = reply.photo_available;
    }
    for (const n of reply.next) g.nexts[n.id] = n;
    if (reply.at) { g.room = reply.at.room; state.visited.add(reply.at.room); }
    if (g.focus !== reply.focus) g.followUp = null;
    g.focus = reply.focus;
    g.seen = reply.seen;
    g.interests = reply.interests;
    g.messages.push({ kind: "guide", reply });
    g.lastAnswer = g.messages.length - 1;
  }
  renderGuide();
}

function startGuide() {
  const { age, interest } = state.prefs;
  state = freshState(state.prefs);
  state.screen = "guide";
  toGuide(() => api.guideStart({ age: age || "", interest: interest.trim() }), null, "Getting ready");
}

function ask(text) {
  if (!text || !state.guide.session || state.guide.busy) return;
  toGuide(() => api.guideMessage(state.guide.session, { text }), text);
}

async function askFollowUp(question) {
  const g = state.guide;
  if (!g.session || !g.focus || g.busy) return;
  const followUp = { question, pending: true };
  g.followUp = followUp;
  updateFollowUp(g);
  try {
    const reply = await api.guideFollowUp(g.session, g.focus, question);
    followUp.answer = reply.answer;
  } catch {
    followUp.error = true;
  }
  followUp.pending = false;
  if (state.guide === g && g.followUp === followUp) updateFollowUp(g, true);
}

function updateFollowUp(g, scroll = false) {
  const panel = app.querySelector("#guide-follow-up");
  if (!panel) return;
  panel.innerHTML = views.guideFollowUp(g.followUp);
  for (const button of app.querySelectorAll('[data-action="guide-follow-up"]')) {
    button.setAttribute("aria-pressed", String(button.dataset.arg === g.followUp.question));
  }
  if (scroll) panel.scrollIntoView({ block: "nearest" });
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

/** Draws a full chat turn. The object card stays mounted during the quick questions. */
function renderGuide() {
  if (settings) return;
  render();
  const newest = app.querySelector(".chat > :last-child");
  newest?.scrollIntoView({ block: state.guide.busy ? "nearest" : "start" });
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
  if (!settings) render();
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

function startWordPuzzle() {
  const letters = state.notes.flatMap(note => note.letters);
  state.step = { kind: "word", letters, selected: [], clue: state.step.visit.final_word_clue };
  render();
}

function solve(step) {
  const word = step.selected.map(index => step.letters[index]).join("");
  call("Trying your word", () => solve(step), () => api.end(state.session, word), result => {
    if (result.solved) {
      state.ending = result;
      state.screen = "end";
    } else {
      state.step = { ...step, feedback: result.hint };
    }
  });
}

function openSettings() {
  settings = { ...state.prefs };
  render();
}

function closeSettings() {
  settings = null;
  render();
}

/** What each data-action button does. `arg` is its data-arg. */
const ACTIONS = {
  setup: openSettings,
  "close-settings": closeSettings,
  "new-visit": () => {
    state = freshState(state.prefs);
    openSettings();
  },
  at: atObject,
  "guide-follow-up": askFollowUp,
  way: id => openSheet("The way", views.waySheet(state, state.guide.nexts[id])),
  "guide-map": () => openSheet("Floor plan", views.guideMapSheet(state)),
  "guide-retry": () => state.guide.retry?.(),
  find: () => findByName(""),
  retry: () => state.retry?.(),
  suggest: word => {
    settings.interest = word;
    document.getElementById("interest").value = word;
  },
  search: () => { showClue(state.firstClue); render(); },
  found: foundIt,
  follow,
  "final-word": startWordPuzzle,
  "word-letter": index => {
    state.step.selected.push(Number(index));
    render();
    app.querySelector('[data-action="word-letter"]:not(:disabled), [data-action="solve-word"]:not(:disabled)')?.focus();
  },
  "word-undo": () => { state.step.selected.pop(); render(); },
  "word-clear": () => { state.step.selected = []; render(); },
  "solve-word": () => solve(state.step),
  guess: index => reveal(state.step, Number(index)),
  hint: () => showHint(state.step),
  answer: () => reveal(state.step, null),
  "collect-letters": () => collectLetters(state.step),
  rate: n => { state.rating = Number(n); render(); },
  map: () => openSheet("Floor plan", views.mapSheet(state)),
  notes: () => openSheet("Field notes", views.notesSheet(state)),
  expand: (url, button) => openViewer(url, button.querySelector("img")?.alt || "The whole object"),
};

function showHint(step) {
  call("Finding a hint", () => showHint(step),
    () => api.hint(state.session, step.object.id),
    result => { state.step = { ...step, ...result }; });
}

function reveal(step, choice) {
  call("Checking the evidence", () => reveal(step, choice),
    () => api.answer(state.session, step.object.id, choice),
    result => {
      if (result.try_again) {
        state.step = { ...step, hint: result.hint, wrong: [...(step.wrong || []), choice] };
        return;
      }
      state.guessed = choice;
      state.unlocked = true;
      state.step = { ...step, object: result.object, visit: {
        ...step.visit,
        ...result,
        guess: { ...step.visit.guess, answer_index: result.answer_index },
      } };
    });
}

function collectLetters(step) {
  call("Revealing your letters", () => collectLetters(step),
    () => api.collectLetters(state.session, step.object.id),
    reward => {
      state.notes.push({ object: step.object, facts: step.visit.facts, letters: reward.letters });
      state.step = { ...step, visit: { ...step.visit, ...reward } };
    });
}

// ---------------------------------------------------------------- rendering

const SCREENS = { welcome: views.welcome, story: views.story, end: views.ending, guide: views.guide };
let shown = "";

function render() {
  const screen = settings ? "setup" : state.screen;
  app.innerHTML = settings ? views.setup(settings, state.screen !== "welcome") : SCREENS[screen](state);
  // A new screen or step starts at the top, with focus on its heading for screen readers.
  // Re-rendering the same step (a guess, a star) keeps the place.
  const step = state.step;
  const key = settings ? screen : `${screen}/${step?.kind}/${step?.clue?.object.id ?? step?.object?.id ?? ""}`;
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
  if (settings && event.target.type === "radio") settings[event.target.name] = event.target.value;
});

app.addEventListener("input", event => {
  if (settings && event.target.id === "interest") settings.interest = event.target.value;
});

app.addEventListener("submit", event => {
  event.preventDefault();
  if (event.target.dataset.form === "ask") return ask(event.target.elements.text.value.trim());
  if (!settings || event.target.dataset.form !== "setup") return;
  const prefs = settings;
  settings = null;
  if (state.screen !== "welcome" && Object.keys(prefs).every(key => prefs[key] === state.prefs[key])) return render();
  state = freshState(prefs);
  if (prefs.mode === "guide") startGuide();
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
