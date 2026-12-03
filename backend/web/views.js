// The screens, as markup. Each view is a function of the app state and returns markup made
// with `html`, which escapes every value from the server. Buttons say what they do with
// data-action (and data-arg); app.js handles the clicks.

import { floorPlan } from "./floorplan.js";
import { html, noDot, raw, safeUrl, tidyDate } from "./util.js";

export const LENGTHS = [
  { id: "short", title: "About 30 minutes", count: 3 },
  { id: "medium", title: "About an hour", count: 5 },
  { id: "long", title: "Two hours or more", count: 8 },
];
export const AGES = [
  { id: "child", title: "Under 12", detail: "Gentle and playful" },
  { id: "teen", title: "12 to 17", detail: "Adventurous, with puzzles" },
  { id: "adult", title: "Adult", detail: "Richer detail and history" },
];
const SUGGESTIONS = ["Animals", "Masks", "Dragons", "Music", "Gold", "Spoons"];

export const objectCount = state => LENGTHS.find(l => l.id === state.prefs.length).count;

const ICONS = {
  close: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>'),
  map: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/></svg>'),
  notes: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="4" width="14" height="17"/><path d="M9 3h6v3H9zM8.5 11h7M8.5 15h7"/></svg>'),
  expand: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg>'),
  back: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>'),
};

const logo = (extra = "") => html`<span class="logo ${extra}" role="img" aria-label="Museum Rietberg"></span>`;
const thumb = url => url ? html`<img class="thumb" src="${safeUrl(url)}" alt="" loading="lazy">` : html`<span class="thumb"></span>`;
const action = (label, name) => html`<div class="action"><button class="btn" data-action="${name}">${label}</button></div>`;

/** A museum photo. Tapping it opens the whole photo full screen. */
const photo = (url, alt, kind) => html`
  <button class="photo ${kind}" data-action="expand" data-arg="${safeUrl(url)}" aria-label="${alt}: show full screen">
    <img src="${safeUrl(url)}" alt="${alt}">
    <span class="expand-hint" aria-hidden="true">${ICONS.expand}</span>
  </button>`;

/** The question the case answers: the one thing to keep in mind. */
const questionCard = (question, label = "The question") =>
  html`<div class="quote"><div class="label">${label}</div><p class="question">${question}</p></div>`;

// ---------------------------------------------------------------- welcome and setup

export function welcome() {
  return html`
    <div class="banner">
      <img src="museum-smaragd.jpg" alt="The Smaragd, the glass entrance pavilion of Museum Rietberg">
      ${logo("white")}
    </div>
    <div class="credit">Photo: Andreas Praefcke, CC BY 3.0</div>
    <div class="col intro">
      <h1 class="title" tabindex="-1">Solve a case on the Smaragd floor</h1>
      <p class="muted">Pick a topic and get a case to solve. It leads you from China to Japan to Africa: follow the clues to real objects and collect evidence from the museum's own records. Three objects take about 30 minutes.</p>
      <button class="btn" data-action="setup">Start</button>
      <p class="caption muted">The case is written by AI. The evidence is quoted from Museum Rietberg's records.</p>
    </div>`;
}

export function setup(state) {
  const p = state.prefs;
  const group = (legend, name, items, detail) => html`
    <fieldset>
      <legend class="headline">${legend}</legend>
      <div class="options">
        ${items.map(o => html`
          <label class="option">
            <span>${o.title}</span><span class="detail">${detail(o)}</span>
            <input type="radio" name="${name}" value="${o.id}" ${p[name] === o.id ? raw("checked") : ""}>
          </label>`)}
      </div>
    </fieldset>`;
  return html`
    <div class="col">
      <div class="topbar">
        <button class="link back" data-action="home">${ICONS.back} Back</button>
        ${logo("small")}
      </div>
      <form class="stack setup" data-form="setup">
        <h1 class="title" tabindex="-1">Your case</h1>
        ${group("How much time do you have?", "length", LENGTHS, o => `${o.count} objects`)}
        ${group("Who is playing?", "age", AGES, o => o.detail)}
        <div>
          <label class="headline" for="interest">What should the case be about?</label>
          <input id="interest" name="interest" class="input" placeholder="e.g. animals, masks, music" value="${p.interest}" autocomplete="off">
          <div class="chips">${SUGGESTIONS.map(w => html`<button type="button" class="chip" data-action="suggest" data-arg="${w}">${w}</button>`)}</div>
        </div>
        <div class="action"><button class="btn" type="submit">Open the case</button></div>
      </form>
    </div>`;
}

// ---------------------------------------------------------------- the case

export function story(state) {
  const found = state.notes.length;
  const total = objectCount(state);
  const searching = state.step.kind === "find";
  const bars = Array.from({ length: total }, (_, i) =>
    html`<span class="${i < found ? "done" : i === found && searching ? "now" : ""}"></span>`);
  return html`
    <header class="storyhead">
      <div class="col row">
        <div class="side"><button class="icon-btn" data-action="leave" aria-label="Leave case">${ICONS.close}</button></div>
        <div class="mid">
          <div class="casetitle">${state.theCase?.title || "Your case"}</div>
          <div class="caption muted count">${found} of ${total} objects found</div>
        </div>
        <div class="side end">
          <button class="icon-btn" data-action="map" aria-label="Floor plan" ${state.plan ? "" : raw("disabled")}>${ICONS.map}</button>
          <button class="icon-btn" data-action="notes" aria-label="Case notes">${ICONS.notes}</button>
        </div>
      </div>
      <div class="col progress" aria-hidden="true">${bars}</div>
    </header>
    <div class="col">${step(state)}</div>`;
}

function step(state) {
  const s = state.step;
  switch (s.kind) {
    case "loading":
      return html`<div class="center" role="status"><div><div class="spinner"></div><div class="small muted">${s.message}</div></div></div>`;
    case "failed":
      return html`<div class="center" role="alert"><div><p>${s.message}</p><button class="btn" data-action="retry">Try again</button></div></div>`;
    case "briefing":
      return briefing(state);
    case "find":
      return find(state, s.clue);
    default:
      return atObject(state, s.object, s.visit);
  }
}

function briefing(state) {
  const c = state.theCase;
  return html`
    <div class="stack page">
      <div><div class="small muted">New case</div><h1 class="title" tabindex="-1">${c.title}</h1></div>
      ${questionCard(c.question)}
      <p class="body-serif">${c.briefing}</p>
      <div>
        <h2 class="headline">How it works</h2>
        <ol class="steps">
          <li><span class="num">1</span>Follow the clue and the map to an object</li>
          <li><span class="num">2</span>Look closely and collect the evidence</li>
          <li><span class="num">3</span>Pick your next lead</li>
        </ol>
        <p class="small muted">After ${objectCount(state)} objects, you solve the case</p>
      </div>
    </div>
    ${action("Start the search", "search")}`;
}

function find(state, clue) {
  const o = clue.object;
  const why = clue.placement?.why;
  const sure = clue.placement?.evidence === "room text";
  return html`
    <div class="stack page">
      <div>
        <div class="small muted">Find object ${state.notes.length + 1} of ${objectCount(state)}</div>
        <h1 class="h3" tabindex="-1">${clue.text}</h1>
      </div>
      ${o.image_url ? html`
        <div>
          ${photo(o.image_url, "A close-up of the object to find", "closeup")}
          <div class="photo-bar caption">
            <span class="muted">A close-up of it</span>
            <button class="link strong" data-action="expand" data-arg="${safeUrl(o.image_url)}">Show the whole object</button>
          </div>
        </div>` : ""}
      ${state.plan && clue.room ? html`
        <div class="card way">
          <h2 class="headline">Room ${clue.room}${clue.room_name ? ` · ${clue.room_name}` : ""}</h2>
          ${floorPlan(state.plan, { from: clue.from_room, to: clue.room, visited: state.visited, frame: "route" })}
          <ol class="steps">${(clue.steps || []).map((s, i) => html`<li><span>${i + 1}</span><span>${s}</span></li>`)}</ol>
          ${why ? html`<p class="caption muted"><b>${sure ? "Likely here" : "Our guess"} ·</b> ${noDot(why)}</p>` : ""}
        </div>` : ""}
    </div>
    ${action("I found it", "found")}`;
}

function atObject(state, o, visit) {
  const meta = [o.place, tidyDate(o.date)].filter(Boolean).join(" · ");
  return html`
    <div class="stack page">
      <div>
        ${o.image_url ? photo(o.image_url, o.name, "large") : ""}
        <h1 class="h2" tabindex="-1">${o.name}</h1>
        <div class="small muted">${meta}</div>
      </div>
      ${visit.guess ? guess(state, visit.guess) : ""}
      ${state.unlocked ? evidence(visit) : ""}
    </div>
    ${state.unlocked && !visit.choices.length ? action("Solve the case", "solve") : ""}`;
}

/** The client's question at this object. The visitor guesses first; any answer reveals the
 *  evidence, and the right answer is marked. */
function guess(state, g) {
  const done = state.unlocked;
  const options = g.options.map((option, i) => {
    if (!done) return html`<button class="btn-line" data-action="guess" data-arg="${i}">${option}</button>`;
    const right = i === g.answer_index;
    const chosen = i === state.guessed;
    return html`
      <div class="opt-done ${right ? "right" : chosen ? "wrong" : ""}">
        <span class="mark" aria-hidden="true">${right ? "✓" : chosen ? "✕" : ""}</span>
        <span>${option}</span>${right ? html`<span class="sr-only">, the right answer</span>` : chosen ? html`<span class="sr-only">, your guess</span>` : ""}
      </div>`;
  });
  let after = "";
  if (!done) after = html`<div class="skip"><button class="link" data-action="skip">Skip to the evidence</button></div>`;
  else if (state.guessed != null) {
    after = html`<p class="verdict" role="status">${state.guessed === g.answer_index ? "Right. Here is the evidence" : "Not quite. Here is what the records say"}</p>`;
  }
  return html`
    <section id="guess">
      <div class="small muted strong">${done ? "Your guess" : "Make a guess"}</div>
      <p class="h3">${g.question}</p>
      <div class="list">${options}</div>
      ${after}
    </section>`;
}

function evidence(visit) {
  return html`
    <section class="stack">
      ${visit.evidence.map(e => html`
        <div class="evidence"><div class="label">Evidence</div><p>${e.text}</p><div class="caption muted">${e.source}</div></div>`)}
      <p class="body-serif">${visit.deduction}</p>
    </section>
    ${visit.choices.length ? html`
      <section>
        <h2 class="headline">Pick your next lead</h2>
        <div class="list">${visit.choices.map(c => html`
          <button class="lead" data-action="follow" data-arg="${c.object}">
            ${thumb(c.image_url)}
            <span><span class="strong">${noDot(c.text)}</span><br><span class="caption muted">${c.where}</span></span>
            <span class="chev" aria-hidden="true">›</span>
          </button>`)}</div>
      </section>` : ""}`;
}

// ---------------------------------------------------------------- the end

export function ending(state) {
  const e = state.ending;
  const x = e.explore;
  const narration = e.narration.map((s, i) =>
    html`${i ? " " : ""}${s.kind === "fact" ? html`<span class="fact">${s.text}</span>` : s.text}`);
  return html`
    <div class="col stack page">
      <div><div class="small muted">Case closed</div><h1 class="title" tabindex="-1">${state.theCase.title}</h1></div>
      ${questionCard(state.theCase.question)}
      <section>
        <h2 class="headline">The answer</h2>
        <p class="body-serif">${narration}</p>
        <p class="caption muted">Text in rust quotes the museum's records.</p>
      </section>
      <section>
        <h2 class="headline">Your evidence</h2>
        ${notesList(state)}
      </section>
      ${e.next_question ? questionCard(e.next_question, "Still open") : ""}
      <section>
        <h2 class="headline">Keep exploring</h2>
        ${x.still_to_discover.length ? html`
          <p class="small muted">These fit your topic too</p>
          <div class="list">${x.still_to_discover.map(s => html`
            <div class="item">${thumb(s.image_url)}<div><div class="serif">${s.name}</div><div class="caption muted">${s.where}</div></div></div>`)}</div>` : ""}
        ${x.rooms_not_visited.length ? html`
          <h3 class="subhead">Rooms nearby you haven't seen yet</h3>
          ${x.rooms_not_visited.map(r => html`<div class="small muted">Room ${r.room} · ${r.name}</div>`)}` : ""}
        ${x.found.length ? html`
          <h3 class="subhead">Read more in the museum's online collection</h3>
          ${x.found.map(f => html`<div class="small more"><a href="${safeUrl(f.url)}" target="_blank" rel="noopener noreferrer">↗ ${f.name}</a></div>`)}` : ""}
      </section>
      <section>
        <h2 class="headline">How did you like this case?</h2>
        <div class="stars">${[1, 2, 3, 4, 5].map(n => html`
          <button class="${n <= state.rating ? "on" : ""}" data-action="rate" data-arg="${n}" aria-label="${n} star${n > 1 ? "s" : ""}" aria-pressed="${n <= state.rating}">${n <= state.rating ? "★" : "☆"}</button>`)}</div>
      </section>
      ${action("New case", "home")}
    </div>`;
}

export function notesList(state) {
  return state.notes.map((n, i) => html`
    <div class="note">
      <div class="item">${thumb(n.object.image_url)}<div><div class="caption muted">Object ${i + 1}</div><div class="serif strong">${n.object.name}</div></div></div>
      ${n.evidence.map(e => html`<p class="note-ev">${e.text}</p>`)}
    </div>`);
}

// ---------------------------------------------------------------- sheets

export function mapSheet(state) {
  const to = state.step?.kind === "find" ? state.clue?.room : null;
  const rooms = state.plan.rooms.filter(r => r.story).sort((a, b) => a.id - b.id);
  return html`
    <div class="stack">
      <div>
        <h2 class="h3 strong">Collection floor, rooms 1–21</h2>
        <p class="small muted">Smaragd, level −1. You arrive by the stairs in Room 1. China is in rooms 1–8, Japan in 9–12 and Africa in 13–21</p>
      </div>
      ${floorPlan(state.plan, { from: state.clue?.from_room, to, visited: state.visited, frame: "wing", big: true })}
      <div class="legend">
        <span><i class="key-you"></i>You</span>
        <span><i class="key-next"></i>Next room</span>
        <span><i class="key-visited"></i>Visited</span>
      </div>
      <div class="rooms">
        ${rooms.map(r => html`
          <div class="roomrow ${r.id === to ? "next" : ""}">
            <b>${r.id}</b>
            <div>
              <div class="serif strong">${r.name}${r.id === to ? html` <span class="label">Next</span>` : state.visited.has(r.id) ? html` <span class="muted caption">✓</span>` : ""}</div>
              <div class="small muted">${r.intro}</div>
            </div>
          </div>`)}
      </div>
      <p class="caption muted">${state.plan.note}</p>
    </div>`;
}

export function notesSheet(state) {
  return html`
    ${state.theCase ? questionCard(state.theCase.question) : ""}
    ${state.notes.length ? notesList(state) : html`<p class="muted">No evidence yet. Find the first object to start your case notes.</p>`}`;
}
