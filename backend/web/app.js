// The StoryAgent web app: the state, what each button does, and rendering. The screens:
//   welcome -> setup -> guide (a chat), or adventure (opening, stops, scenes) -> ending
//
//   app.js        state and actions (this file)
//   views.js      the screens, as markup
//   floorplan.js  the floor plan drawing
//   api.js        the story server's endpoints
//   util.js       escaping and small helpers

import * as api from "./api.js";
import * as views from "./views.js";

const { objectCount } = views;

const app = document.getElementById("app");
const sheet = document.getElementById("sheet");
const viewer = document.getElementById("viewer");

const FAILED = "The story server didn't answer. Check that it's running, then try again.";

function freshState(prefs = { mode: "guide", length: "short", age: "adult", interest: "" }) {
  return {
    screen: "welcome",          // welcome | setup | story | end | guide
    step: null,                 // {kind: loading | failed | briefing | at | chapter, ...}
    waiting: false,             // a guess or hint is with the server; the step stays on screen
    prefs,
    session: null,
    adventure: null,
    plan: null,
    room: null,
    notes: [],                  // [{object, facts}] for each completed stop
    log: [],                    // markup of the adventure's earlier steps, kept above like a chat
    atId: null,                 // the adventure stop whose object questions are about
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
      seen: 0, interests: [], room: null, atName: null, busy: false, retry: null, nexts: {}, photo: null,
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
  if (reply.ask_room) {                         // a photo, but where are they? They pick a room
    g.messages.push({ kind: "room", read: reply.read, rooms: reply.rooms });
  } else if (reply.objects) {                   // photo matches: the visitor picks one
    g.messages.push({ kind: "pick", read: reply.read, objects: reply.objects, ask: reply.ask });
  } else {
    if (reply.session && state.screen === "guide") {
      g.session = reply.session;
      g.plan = reply.exhibition;
      g.photoAvailable = reply.photo_available;
    }
    for (const n of [...reply.next, ...(reply.picks || [])]) g.nexts[n.id] = n;
    if (reply.at) {
      g.room = reply.at.room;
      g.atName = reply.at.name;
      if (state.screen === "guide") state.visited.add(reply.at.room);  // the adventure map shows its own stops
    }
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
  if (!text || state.guide.busy) return;
  if (state.screen === "story") {       // in an adventure: about the object at this stop
    const at = state.atId;
    return toGuide(async () => api.guideMessage(await guideSession(), { text, at }), text);
  }
  if (!state.guide.session) return;
  toGuide(() => api.guideMessage(state.guide.session, { text }), text);
}

/** The adventure borrows a guide session for questions and photos, opened at the first one. */
async function guideSession() {
  const g = state.guide;
  if (!g.session) {
    const r = await api.guideStart({ interest: state.prefs.interest.trim() });
    g.session = r.session;
    g.plan = r.exhibition;
  }
  return g.session;
}

function atObject(id) {
  if (sheet.open) sheet.close();
  if ((!state.guide.session && state.screen !== "story") || state.guide.busy) return;
  const name = state.guide.nexts[id]?.name;
  toGuide(async () => api.guideMessage(await guideSession(), { at: id }), name ? `I'm at: ${name}` : "I'm looking at this one");
}

/** A photo from the camera, made smaller in the browser before it is sent. */
function sendPhoto(file) {
  if (!file || !state.guide.photoAvailable || state.guide.busy) return;
  const g = state.guide;
  const room = state.screen === "guide" ? g.room : state.room;
  toGuide(async () => api.photo(g.photo = await shrink(file), g.session, room), "Photo sent", "Looking at your photo");
}

/** The same photo again, once the visitor has said which room they are in (or that they aren't sure). */
function photoInRoom(room) {
  const g = state.guide;
  if (!g.photo || g.busy) return;
  if (!room) return toGuide(() => api.photo(g.photo, g.session, null, { anywhere: true }), "I'm not sure", "Looking at your photo");
  g.room = Number(room);
  toGuide(() => api.photo(g.photo, g.session, g.room, { confirmed: true }), `I'm in Room ${room}`, "Looking at your photo");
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
  watching?.abort();
  watching = new AbortController();
  const { signal } = watching;
  const stop = () => watching.abort();
  addEventListener("wheel", stop, { once: true, passive: true, signal });
  addEventListener("touchmove", stop, { once: true, passive: true, signal });
  for (const img of newest.querySelectorAll("img")) {
    if (!img.complete) img.addEventListener("load", () => glide(place(), 0), { once: true, signal });
  }
}
let watching = null;   // the newest answer's photo listeners, dropped once the visitor scrolls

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
 * Shows a loading step while the story server works, then applies its answer. With `inPlace`
 * (a guess, a hint) the step stays on screen instead, so the page keeps its place. If the
 * visitor left the adventure or started another call meanwhile, the answer is dropped. On
 * failure the visitor gets a step to try again.
 */
async function call(message, again, request, apply, { inPlace = false } = {}) {
  const run = ++state.run;
  const mine = state;
  state.screen = "story";
  if (inPlace) state.waiting = true;
  else state.step = { kind: "loading", message };
  state.retry = again;
  render();
  try {
    const answer = await request();
    if (state !== mine || state.run !== run) return;
    state.waiting = false;
    apply(answer);
  } catch (error) {
    if (state !== mine || state.run !== run) return;
    console.error(error);
    state.waiting = false;
    state.step = { kind: "failed", message: error.status === 503 ? "Your story couldn’t be created this time." : FAILED };
  }
  render();
}

// ---------------------------------------------------------------- actions

function updateInterest(input) {
  state.prefs.interest = input.value;
  input.form.querySelector('[type="submit"]').disabled = state.prefs.mode === "adventure" && !input.value.trim();
}

const recentKey = "adventure.recentObjects";
function recentObjects() {
  try {
    const saved = JSON.parse(localStorage.getItem(recentKey));
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

function rememberStop(id) {
  const recent = recentObjects().filter(previous => previous !== id);
  try {
    localStorage.setItem(recentKey, JSON.stringify([...recent, id].slice(-24)));
  } catch {
    // A visit still works when the browser disables local storage.
  }
}

function beginStory() {
  if (!state.prefs.interest.trim()) return;
  state = freshState(state.prefs);
  const { interest, age, mode } = state.prefs;
  call("Preparing your mission", beginStory,
    () => api.start({ interest: interest.trim(), age, count: objectCount(state), mode, recent: recentObjects() }),
    r => {
      state.session = r.session;
      rememberStop(r.clue.id);
      state.adventure = { title: r.title, briefing: r.briefing, first: r.clue };
      state.plan = r.exhibition;
      state.guide.photoAvailable = r.photo_available;
      state.room = r.clue.from_room;
      state.step = { kind: "briefing" };
    });
}

/** Keeps the step that is ending (and any questions asked during it) above the next one. */
function archive() {
  if (!["briefing", "at", "chapter"].includes(state.step?.kind)) return;
  state.log.push(views.pastStep(state, state.guide.messages));
  state.guide.messages = [];
  state.guide.lastAnswer = -1;
}

function adventureWay(id) {
  const stop = state.step.kind === "briefing" ? state.adventure.first : state.step.next;
  if (stop?.id === id) openSheet("Next stop", views.waySheet(state.plan, state.visited, stop, "adventure-at"));
}

function adventureAt(id) {
  if (sheet.open) sheet.close();
  if (state.guide.busy) return;   // the open question's answer still belongs to this stop
  const session = state.session;
  const isLast = state.notes.length + 1 >= objectCount(state);
  archive();
  call("Opening the next scene", () => adventureAt(id), async () => {
    const { clue } = await api.clue(session, id);
    const visit = await api.arrive(session, id, isLast);
    return { clue, visit };
  }, ({ clue, visit }) => {
    state.room = clue.room;
    state.visited.add(clue.room);
    state.guessed = null;
    state.unlocked = false;
    state.step = { kind: "at", object: { ...clue.object, room: clue.room, room_name: clue.room_name }, visit };
    state.atId = id;
  });
}

function continueStory() {
  if (state.guide.busy) return;
  const next = state.step.visit.chapter.next;
  if (next) rememberStop(next.id);
  archive();
  state.step = { kind: "chapter", ...state.step.visit.chapter };
  render();
}

function readEnding() {
  call("Opening the ending", readEnding, () => api.end(state.session), result => {
    state.ending = result;
    state.screen = "end";
  });
}

function goHome() {
  state = freshState();
  render();
}

/** The guide closes at once; an adventure asks first, since its progress would be lost. */
function mayLeave() {
  return state.screen === "guide" || confirm("Leave the adventure? Your progress will be lost.");
}

// The phone's back button or swipe leaves the guide or adventure, instead of leaving the site:
// entering one adds a history entry, and going back from it returns to the start.
const IN_VISIT = new Set(["guide", "story", "end"]);
let visitEntry = false;
function trackVisit() {
  if (IN_VISIT.has(state.screen) && !visitEntry) {
    history.pushState({ visit: true }, "");
    visitEntry = true;
  } else if (!IN_VISIT.has(state.screen) && visitEntry) {
    visitEntry = false;
    if (history.state?.visit) history.back();
  }
}
addEventListener("popstate", () => {
  if (!visitEntry) return;
  visitEntry = false;
  if (state.screen === "end" || mayLeave()) goHome();
  else trackVisit();                    // stayed in the adventure: put the entry back
});

/** What each data-action button does. `arg` is its data-arg. */
const ACTIONS = {
  setup: () => { state.screen = "setup"; render(); },
  home: goHome,
  leave: () => { if (mayLeave()) goHome(); },
  at: atObject,
  way: id => openSheet("Next stop", views.waySheet(state.guide.plan, state.visited, state.guide.nexts[id])),
  nexts: () => openSheet("Where to go next", views.nextsSheet(state.guide.messages[state.guide.lastAnswer].reply.next)),
  "guide-map": () => openSheet("Floor plan", views.visitMapSheet(state.guide.plan, state.guide.room, state.visited)),
  "guide-retry": () => state.guide.retry?.(),
  "photo-anywhere": () => photoInRoom(null),
  find: () => findByName(""),
  retry: () => state.retry?.(),
  suggest: word => {
    const input = document.getElementById("interest");
    input.value = word;
    updateInterest(input);
  },
  "adventure-way": adventureWay,
  "adventure-at": adventureAt,
  "continue-story": continueStory,
  "read-ending": readEnding,
  guess: index => reveal(state.step, Number(index)),
  hint: () => showHint(state.step),
  answer: () => reveal(state.step, null),
  rate: n => { state.rating = Number(n); render(); },
  map: () => openSheet("Floor plan", views.visitMapSheet(state.plan, state.room, state.visited)),
  notes: () => openSheet("Field notes", views.notesSheet(state)),
  expand: (url, button) => openViewer(url, button.querySelector("img")?.alt || "The whole object"),
};

function showHint(step) {
  call("Finding a hint", () => showHint(step),
    () => api.hint(state.session, step.object.id),
    result => { state.step = { ...step, ...result }; }, { inPlace: true });
}

function reveal(step, choice) {
  call("Checking your answer", () => reveal(step, choice),
    () => api.answer(state.session, step.object.id, choice),
    result => {
      if (result.try_again) {
        state.step = { ...step, hint: result.hint, wrong: [...(step.wrong || []), choice] };
        return;
      }
      state.guessed = choice;
      state.unlocked = true;
      const object = { ...step.object, ...result.object };
      state.notes.push({ object, facts: step.visit.about });
      state.step = { ...step, object, visit: {
        ...step.visit,
        ...result,
        guess: { ...step.visit.guess, answer_index: result.answer_index },
      } };
    }, { inPlace: true });
}

// ---------------------------------------------------------------- rendering

const SCREENS = { welcome: views.welcome, setup: views.setup, story: views.story, end: views.ending, guide: views.guide };
let shown = "";

function render() {
  app.innerHTML = SCREENS[state.screen](state);
  trackVisit();
  // A new screen or step starts at the top, with focus on its heading for screen readers.
  // Re-rendering the same step (a guess, a star) keeps the place.
  const step = state.step;
  const key = `${state.screen}/${step?.kind}/${step?.object?.id ?? ""}`;
  if (key !== shown && state.screen === "story" && shown.startsWith("story/")) {
    shown = key;
    const newest = app.querySelector(".chat > :not(.past)");
    if (newest) {
      newest.classList.add("enter");
      glide(Math.min(document.documentElement.scrollHeight - innerHeight,
        scrollY + newest.getBoundingClientRect().top - 72));
      newest.querySelector("h1, h2")?.focus({ preventScroll: true });
    }
  } else if (key !== shown) {
    gliding++;  // a glide still running from the last step would carry the new screen down again
    window.scrollTo(0, 0);
    if (shown) app.querySelector("h1, .adventure-stop h2")?.focus({ preventScroll: true });
    shown = key;
  }
}

function openSheet(title, body) {
  sheet.innerHTML = `<div class="sheethead"><h2>${title}</h2><button data-action="close-sheet">Done</button></div>
    <div class="sheetbody">${body}</div>`;
  if (sheet.open) sheet.querySelector("[data-action=close-sheet]").focus();
  else sheet.showModal();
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
  if (button?.closest(".past") && button.dataset.action !== "expand") return;
  if (state.waiting && button?.dataset.action !== "expand") return;   // a guess or hint is on its way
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
  if (event.target.id === "interest") updateInterest(event.target);
});

app.addEventListener("submit", event => {
  event.preventDefault();
  if (event.target.dataset.form === "ask") return ask(event.target.elements.text.value.trim());
  if (event.target.dataset.form === "room") return photoInRoom(event.target.elements.room.value);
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
