// The screens, as markup. Each view is a function of the app state and returns markup made
// with `html`, which escapes every value from the server. Buttons say what they do with
// data-action (and data-arg); app.js handles the clicks.

import { floorPlan } from "./floorplan.js";
import { html, imageUrl, noDot, raw, safeUrl, tidyDate } from "./util.js";

export const MODES = [
  { id: "guide", title: "Personal Guide", detail: "Ask questions and find objects that interest you" },
  { id: "adventure", title: "Adventure", detail: "Follow a story, test clues and choose what happens next" },
];
export const LENGTHS = [
  { id: "short", title: "About 30 minutes", count: 3 },
  { id: "medium", title: "About an hour", count: 5 },
  { id: "long", title: "Two hours or more", count: 8 },
];
export const AGES = [
  { id: "child", title: "Curious Kids", detail: "Around 6–11 · Spot details and discover surprises" },
  { id: "teen", title: "Teen Investigators", detail: "Around 12–17 · Connect clues and test your ideas" },
  { id: "adult", title: "Adult Explorers", detail: "Around 18+ · Dig into history and context" },
];
const SUGGESTIONS = ["Animals", "Masks", "Dragons", "Music", "Making things", "Travel"];

export const objectCount = state => LENGTHS.find(l => l.id === state.prefs.length).count;

const WORDS = {
  adventure: {
    notes: "Field notes", found: "clues collected", fresh: "Your mission",
    thread: "Your goal", begin: "Follow the first clue",
    how: ["Follow the map to an object", "Solve its clue to collect letters", "Use all your letters to spell the word that completes your mission"],
    after: n => `You’ll collect letters at ${n} stops. They may arrive out of order.`,
    find: (n, t) => `Find object ${n} of ${t}`, here: "I found it",
    next: "Where will you investigate next?", done: "Mission complete",
    answer: "How it turned out", collected: "Your field notes",
    rate: "How did you like this adventure?", again: "New visit",
    empty: "Your clues will appear here as you collect them.",
  },
};
export const words = state => WORDS[state.prefs.mode];

const ICONS = {
  map: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/></svg>'),
  notes: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="4" width="14" height="17"/><path d="M9 3h6v3H9zM8.5 11h7M8.5 15h7"/></svg>'),
  expand: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg>'),
  camera: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>'),
  send: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M13 6l6 6-6 6"/></svg>'),
  search: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/></svg>'),
  back: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>'),
};

const logo = (extra = "") => html`<span class="logo ${extra}" role="img" aria-label="Museum Rietberg"></span>`;
const thumb = url => url ? html`<img class="thumb" src="${imageUrl(url)}" alt="" loading="lazy">` : html`<span class="thumb"></span>`;
const action = (label, name) => html`<div class="action"><button class="btn" data-action="${name}">${label}</button></div>`;
const settingsButton = () => html`<button class="link back" data-action="setup">${ICONS.back} Settings</button>`;

/** A museum photo. Tapping it opens the whole photo full screen. */
const photo = (url, alt, kind = "") => html`
  <button class="photo ${kind}" data-action="expand" data-arg="${imageUrl(url)}" aria-label="${alt}: show full screen">
    <img src="${imageUrl(url)}" alt="${alt}">
    <span class="expand-hint" aria-hidden="true">${ICONS.expand}</span>
  </button>`;

/** The question the case answers: the one thing to keep in mind. */
const questionCard = (question, label) =>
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
      <h1 class="title" tabindex="-1">Explore the Smaragd floor your way</h1>
      <p class="muted">Ask a personal guide about twenty remarkable objects, or follow an adventure and investigate the clues yourself.</p>
      <button class="btn" data-action="setup">Start</button>
      <p class="caption muted">The adventure is fictional. Object details are drawn from Museum Rietberg’s collection and linked sources.</p>
    </div>`;
}

export function setup(p, visiting) {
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
        <button class="link back" data-action="close-settings">${ICONS.back} ${visiting ? "Back to visit" : "Back"}</button>
        ${logo("small")}
      </div>
      <form class="stack setup" data-form="setup">
        <h1 class="title" tabindex="-1">Your visit</h1>
        ${group("How do you want to explore?", "mode", MODES, o => o.detail)}
        ${group("How much time do you have?", "length", LENGTHS, o => `${o.count} planned stops`)}
        ${group("Who is visiting?", "age", AGES, o => o.detail)}
        <div>
          <label class="headline" for="interest">What are you interested in? (optional)</label>
          <input id="interest" name="interest" class="input" placeholder="e.g. animals, masks, music" value="${p.interest}" autocomplete="off">
          <div class="chips">${SUGGESTIONS.map(w => html`<button type="button" class="chip" data-action="suggest" data-arg="${w}">${w}</button>`)}</div>
        </div>
        ${visiting ? html`<p class="small muted">Changing your settings starts a new visit.</p>` : ""}
        <div class="action"><button class="btn" type="submit">${visiting ? "Apply settings" : "Start visit"}</button></div>
      </form>
    </div>`;
}

// ---------------------------------------------------------------- the case

export function story(state) {
  const found = state.notes.length;
  const total = objectCount(state);
  const searching = state.step.kind === "find";
  const w = words(state);
  const bars = Array.from({ length: total }, (_, i) =>
    html`<span class="${i < found ? "done" : i === found && searching ? "now" : ""}"></span>`);
  return html`
    <header class="storyhead">
      <div class="col row">
        <div class="side">${settingsButton()}</div>
        <div class="mid">
          <div class="casetitle">${state.theCase?.title || w.fresh}</div>
          <div class="caption muted count">${found} of ${total} ${w.found}</div>
        </div>
        <div class="side end">
          <button class="icon-btn" data-action="map" aria-label="Floor plan" ${state.plan ? "" : raw("disabled")}>${ICONS.map}</button>
          <button class="icon-btn" data-action="notes" aria-label="${w.notes}">${ICONS.notes}</button>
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
    case "word":
      return wordPuzzle(s);
    default:
      return atObject(state, s.object, s.visit);
  }
}

function briefing(state) {
  const c = state.theCase;
  const w = words(state);
  return html`
    <div class="stack page">
      <div><div class="small muted">${w.fresh}</div><h1 class="title" tabindex="-1">${c.title}</h1></div>
      <div class="stack">
        ${c.briefing.split("\n\n").map(paragraph => html`<p class="body-serif">${paragraph}</p>`)}
      </div>
      ${questionCard(c.question, w.thread)}
      <div>
        <h2 class="headline">How it works</h2>
        <ol class="steps">
          ${w.how.map((text, i) => html`<li><span class="num">${i + 1}</span>${text}</li>`)}
        </ol>
        <p class="small muted">${w.after(objectCount(state))}</p>
      </div>
    </div>
    ${action(w.begin, "search")}`;
}

function find(state, clue) {
  const o = clue.object;
  const why = clue.placement?.why;
  const sure = clue.placement?.evidence === "room text";
  return html`
    <div class="stack page">
      <div>
        <div class="small muted">${words(state).find(state.notes.length + 1, objectCount(state))}</div>
        <h1 class="h3" tabindex="-1">${clue.text}</h1>
      </div>
      ${o.image_url ? html`
        <div>
          ${photo(o.image_url, "The object to find")}
          <p class="caption muted photo-note">Tap the photo to see it full screen</p>
        </div>` : ""}
      ${state.plan && clue.room ? html`
        <div class="card way">
          <h2 class="headline">Room ${clue.room}${clue.room_name ? ` · ${clue.room_name}` : ""}</h2>
          ${floorPlan(state.plan, { from: clue.from_room, to: clue.room, visited: state.visited, frame: "route" })}
          <ol class="steps">${(clue.steps || []).map((s, i) => html`<li><span>${i + 1}</span><span>${s}</span></li>`)}</ol>
          ${why ? html`<p class="caption muted"><b>${sure ? "Likely here" : "Our guess"} ·</b> ${noDot(why)}</p>` : ""}
        </div>` : ""}
    </div>
    ${action(words(state).here, "found")}`;
}

function atObject(state, o, visit) {
  const meta = tidyDate(o.date);
  return html`
    <div class="stack page">
      <div>
        ${o.image_url ? photo(o.image_url, o.name || "Object at this stop", "large") : ""}
        <h1 class="h2" tabindex="-1">${o.name || "Look closely"}</h1>
        ${meta ? html`<div class="small muted">${meta}</div>` : ""}
      </div>
      ${visit.chapter ? html`<p class="body-serif">${visit.chapter}</p>` : ""}
      ${visit.guess ? guess(state, visit.guess) : ""}
      ${state.unlocked ? solvedStop(state, visit) : ""}
    </div>`;
}

function guess(state, g) {
  const done = state.unlocked;
  const { hint, wrong = [] } = state.step;
  const options = g.options.map((option, i) => {
    if (!done && !wrong.includes(i)) return html`<button class="btn-line" data-action="guess" data-arg="${i}">${option}</button>`;
    const right = i === g.answer_index;
    const chosen = wrong.includes(i);
    return html`
      <div class="opt-done ${right ? "right" : chosen ? "wrong" : ""}">
        <span class="mark" aria-hidden="true">${right ? "✓" : chosen ? "✕" : ""}</span>
        <span>${option}</span>${right ? html`<span class="sr-only">, the right answer</span>` : chosen ? html`<span class="sr-only">, incorrect</span>` : ""}
      </div>`;
  });
  return html`
    <section id="guess">
      ${!done ? html`<p class="small muted">${g.prompt}</p>` : ""}
      <p class="h3">${g.question}</p>
      ${!done && hint ? html`<p role="status" class="verdict">${wrong.length ? "Try again. " : ""}<b>Hint</b> ${hint}</p>` : ""}
      <div class="list">${options}</div>
      ${done
        ? html`<p class="verdict" role="status">${state.guessed == null ? "Here’s what to look for." : "You found the clue."}</p>`
        : html`<div class="skip">${hint
          ? html`<button class="link" data-action="answer">Reveal the answer</button>`
          : html`<button class="link" data-action="hint">Get a hint</button>`}</div>`}
    </section>`;
}

function solvedStop(state, visit) {
  const w = words(state);
  const letterLabel = visit.letter_count === 1 ? "letter" : "letters";
  const sources = new Map(visit.facts.map(fact => [fact.url || fact.source, fact]));
  return html`
    <section class="stack">
      <h2 class="headline">About this object</h2>
      <div class="evidence">
        ${visit.facts.map(fact => html`<p>${fact.text}</p>`)}
        ${Array.from(sources.values(), factSource)}
      </div>
      ${visit.letters ? html`<div class="quote" role="status">
        <div class="label">Your secret ${letterLabel}</div>
        <p class="question">${visit.letters.join(" · ")}</p>
      </div>` : action(`Reveal my ${letterLabel}`, "collect-letters")}
    </section>
    ${visit.choices.length ? html`
      <section>
        <h2 class="headline">${w.next}</h2>
        <div class="list">${visit.choices.map(c => html`
          <button class="lead" data-action="follow" data-arg="${c.object}">
            ${thumb(c.image_url)}
            <span><span class="strong">${noDot(c.text)}</span><br><span class="caption muted">${c.where}</span></span>
            <span class="chev" aria-hidden="true">›</span>
          </button>`)}</div>
      </section>` : ""}
    ${visit.final_word_clue ? action("Solve the final word", "final-word") : ""}`;
}

function wordPuzzle(puzzle) {
  const { letters, selected, clue, feedback } = puzzle;
  const word = selected.map(index => letters[index]).join("");
  const disabled = condition => condition ? raw("disabled") : "";
  return html`
    <section class="stack page">
      <h1 class="title" tabindex="-1">Spell the final word</h1>
      ${questionCard(clue, "Final clue")}
      <p class="small muted">Tap your ${letters.length} letters in the order you want to use them.</p>
      <div class="chips" role="group" aria-label="Collected letters">
        ${letters.map((letter, i) => html`
          <button type="button" class="btn-line" data-action="word-letter" data-arg="${i}"
            ${disabled(selected.includes(i))}>${letter}</button>`)}
      </div>
      <div class="quote" aria-live="polite">
        <div class="label">Your word</div>
        <p class="question">${word || "Pick your first letter"}</p>
      </div>
      ${feedback ? html`<p class="verdict" role="status">That word didn’t work. ${feedback}</p>` : ""}
      <div class="row-buttons">
        <button type="button" class="btn-line" data-action="word-undo" ${disabled(!selected.length)}>Undo</button>
        <button type="button" class="btn-line" data-action="word-clear" ${disabled(!selected.length)}>Clear</button>
        <button type="button" class="btn" data-action="solve-word" ${disabled(selected.length !== letters.length)}>Try word</button>
      </div>
    </section>`;
}

// ---------------------------------------------------------------- the end

export function ending(state) {
  const e = state.ending;
  const x = e.explore;
  const w = words(state);
  const narration = e.narration.map((s, i) =>
    html`${i ? " " : ""}${s.kind === "fact" ? html`<span class="fact">${s.text}</span>` : s.text}`);
  return html`
    <div class="col stack page">
      <div>${settingsButton()}</div>
      <div><div class="small muted">${w.done}</div><h1 class="title" tabindex="-1">${state.theCase.title}</h1></div>
      <section>
        <h2 class="headline">${w.answer}</h2>
        <p class="small muted">You solved the word <strong>${e.word}</strong>.</p>
        <p class="body-serif">${narration}</p>
      </section>
      <section>
        <h2 class="headline">${w.collected}</h2>
        ${notesList(state)}
      </section>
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
        <h2 class="headline">${w.rate}</h2>
        <div class="stars">${[1, 2, 3, 4, 5].map(n => html`
          <button class="${n <= state.rating ? "on" : ""}" data-action="rate" data-arg="${n}" aria-label="${n} star${n > 1 ? "s" : ""}" aria-pressed="${n <= state.rating}">${n <= state.rating ? "★" : "☆"}</button>`)}</div>
      </section>
      ${action(w.again, "new-visit")}
    </div>`;
}

export function notesList(state) {
  return state.notes.map((n, i) => html`
    <div class="note">
      <div class="item">${thumb(n.object.image_url)}<div><div class="caption muted">Object ${i + 1}</div><div class="serif strong">${n.object.name}</div></div></div>
      ${n.facts.map(fact => html`<p class="note-ev">${fact.text}</p>`)}
      <p class="note-ev">${n.letters.length === 1 ? "Letter" : "Letters"} <strong>${n.letters.join(" · ")}</strong></p>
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
    ${state.theCase ? questionCard(state.theCase.question, words(state).thread) : ""}
    ${state.notes.length ? notesList(state) : html`<p class="muted">${words(state).empty}</p>`}`;
}

// ---------------------------------------------------------------- the guide

/** One conversation: the visitor's words, the guide's answers with next stops, photo matches. */
export function guide(state) {
  const g = state.guide;
  return html`
    <header class="storyhead">
      <div class="col row">
        <div class="side">${settingsButton()}</div>
        <div class="mid">
          <div class="casetitle">Your guide</div>
          <div class="caption muted count">${g.seen < objectCount(state)
            ? `${g.seen} of ${objectCount(state)} planned stops` : `${g.seen} stops seen`}${g.interests.length ? ` · ${g.interests.slice(0, 3).join(", ")}` : ""}</div>
        </div>
        <div class="side end">
          <button class="icon-btn" data-action="guide-map" aria-label="Floor plan" ${g.plan ? "" : raw("disabled")}>${ICONS.map}</button>
          <button class="icon-btn" data-action="find" aria-label="Find an object by name">${ICONS.search}</button>
        </div>
      </div>
    </header>
    <div class="col chat" aria-live="polite">
      <h1 class="sr-only" tabindex="-1">Your guide</h1>
      ${g.messages.map((m, i) => message(m, i, g))}
    </div>
    <form class="col composer" data-form="ask">
      <label class="icon-btn camera" aria-label="Take a photo of an object or its label" title="${g.photoAvailable ? "Find by photo" : "Photo lookup requires a configured model"}">
        ${ICONS.camera}<input type="file" accept="image/*" capture="environment" data-photo hidden ${g.photoAvailable ? "" : raw("disabled")}>
      </label>
      <input class="input" name="text" placeholder="Ask about an object…" autocomplete="off" maxlength="400" ${g.busy ? raw("disabled") : ""}>
      <button class="icon-btn send" type="submit" aria-label="Send" ${g.busy ? raw("disabled") : ""}>${ICONS.send}</button>
    </form>`;
}

function message(m, i, g) {
  switch (m.kind) {
    case "you":
      return html`<div class="msg you">${m.text}</div>`;
    case "pending":
      return html`<div class="msg guide pending" role="status"><div class="spinner"></div><span class="small muted">${m.text}</span></div>`;
    case "failed":
      return html`<div class="msg guide" role="alert"><p>${m.text}</p><button class="link strong" data-action="guide-retry">Try again</button></div>`;
    case "pick":
      return html`
        <div class="msg guide">
          ${m.read ? html`<p class="small muted">I see: ${m.read}</p>` : ""}
          <p>${m.objects.length ? "Which one is it?" : "I couldn't match that to an object on display. Try again, or find it by name."}</p>
          <div class="list">${m.objects.map(o => html`
            <button class="lead" data-action="at" data-arg="${o.id}" ${i < g.messages.length - 1 ? raw("disabled") : ""}>
              ${thumb(o.image_url)}
              <span><span class="strong">${o.name}</span><br><span class="caption muted">Room ${o.room} · ${o.room_name}</span></span>
            </button>`)}</div>
          <p class="caption muted">The photo is sent once to the AI to recognise the object, and isn't stored.</p>
        </div>`;
    default:
      return guideAnswer(m.reply, i === g.lastAnswer, g);
  }
}

function factSource(fact) {
  return html`<div class="caption muted">${fact.url
    ? html`<a href="${safeUrl(fact.url)}" target="_blank" rel="noopener noreferrer">${fact.source}</a>`
    : fact.source}</div>`;
}

export function guideFollowUp(followUp) {
  if (!followUp) return "";
  if (followUp.pending) return html`<p class="small muted">Getting your answer…</p>`;
  if (followUp.error) return html`<p class="small">The answer didn’t load. Tap the question to try again.</p>`;
  return html`${followUp.answer.map(fact => html`
    <div class="evidence"><p>${fact.text}</p>${factSource(fact)}</div>`)}`;
}

function guideAnswer(r, latest, guideState) {
  const at = r.at;
  return html`
    <div class="msg guide" ${latest ? raw('id="latest"') : ""}>
      ${at ? html`
        <div class="at">
          ${at.image_url ? photo(at.image_url, at.name, "large") : ""}
          <h2 class="h3 strong">${at.name}</h2>
          <div class="caption muted">${[at.place, tidyDate(at.date), `Room ${at.room} · ${at.room_name}`].filter(Boolean).join(" · ")}</div>
        </div>` : ""}
      <div class="stack answer">${r.answer.map(s => s.kind === "fact"
        ? html`<div class="evidence"><div class="label">${s.label || "Museum context"}</div><p>${s.text}</p>${factSource(s)}</div>`
        : html`<p class="body-serif">${s.text}</p>`)}</div>
      ${latest && r.questions?.length ? html`
        <div class="guide-follow-ups">
          <div class="chips" role="group" aria-label="Ask about this object">${r.questions.map(q => html`
            <button type="button" class="chip" data-action="guide-follow-up" data-arg="${q.id}"
              aria-pressed="${q.id === guideState.followUp?.question}" ${guideState.busy ? raw("disabled") : ""}>${q.label}</button>`)}</div>
          <div id="guide-follow-up" aria-live="polite" aria-atomic="true">${guideFollowUp(guideState.followUp)}</div>
        </div>` : ""}
      ${r.next.length ? html`
        <div class="nexts">
          <h3 class="subhead">Where to go next</h3>
          <div class="list">${r.next.map(n => html`
            <div class="next card">
              <div class="item">${thumb(n.image_url)}<div><div class="strong">${n.name}</div><div class="caption muted">Room ${n.room} · ${n.room_name} · ${n.near}</div></div></div>
              <p class="small">${n.why}</p>
              <div class="row-buttons">
                <button class="btn-line small" data-action="way" data-arg="${n.id}">Show the way</button>
                <button class="btn small" data-action="at" data-arg="${n.id}" ${latest ? "" : raw("disabled")}>I'm here</button>
              </div>
            </div>`)}</div>
        </div>` : ""}
    </div>`;
}

/** The way to a suggested stop: the floor plan and the steps. */
export function waySheet(state, n) {
  return html`
    <div class="stack">
      <div><h2 class="h3 strong">Room ${n.room} · ${n.room_name}</h2><p class="small muted">${n.name}</p></div>
      ${floorPlan(state.guide.plan, { from: n.from_room, to: n.room, visited: state.visited, frame: "route" })}
      <ol class="steps way-steps">${n.steps.map((s, i) => html`<li><span>${i + 1}</span><span>${s}</span></li>`)}</ol>
    </div>`;
}

export function guideMapSheet(state) {
  return html`
    <div class="stack">
      <div>
        <h2 class="h3 strong">Collection floor, rooms 1–21</h2>
        <p class="small muted">China is in rooms 1–8, Japan in 9–12 and Africa in 13–21. Rooms you've seen something in are shaded</p>
      </div>
      ${floorPlan(state.guide.plan, { from: state.guide.room, visited: state.visited, frame: "wing", big: true })}
    </div>`;
}

/** Find an object by its name or inventory number. */
export function findSheet(results, query = "") {
  return html`
    <form class="stack" data-form="find">
      <div class="find-row">
        <input class="input" name="query" placeholder="Name or inventory number" value="${query}" autocomplete="off" aria-label="Name or inventory number">
        <button class="btn" type="submit">Find</button>
      </div>
      ${results ? (results.length ? html`<div class="list">${results.map(o => html`
        <button type="button" class="lead" data-action="at" data-arg="${o.id}">
          ${thumb(o.image_url)}
          <span><span class="strong">${o.name}</span><br><span class="caption muted">Room ${o.room} · ${o.room_name}</span></span>
        </button>`)}</div>` : html`<p class="muted">No featured object matches that.</p>`) : ""}
    </form>`;
}
