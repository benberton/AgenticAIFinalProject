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
// Interest buttons. The adventure's fit its missions; the guide's are topics this floor has many objects for.
const SUGGESTIONS = ["Animals", "Masks", "Dragons", "Music", "Making things", "Travel"];
const GUIDE_TOPICS = ["Masks", "Buddhas and gods", "Animals", "Mythical creatures", "Music", "Painting", "Clay and pottery"];

export const objectCount = state => LENGTHS.find(l => l.id === state.prefs.length).count;

const WORDS = {
  guide: {
    about: "What are you interested in? (optional)", open: "Start the guide",
  },
  adventure: {
    about: "What should your adventure follow? (optional)", open: "Start the adventure",
    leave: "Leave adventure", notes: "Field notes", found: "clues collected", fresh: "Your mission",
    thread: "The question", begin: "Follow the first clue",
    how: ["Follow the map to an object", "Look closely and decide what the evidence shows", "Choose which lead to follow next"],
    after: n => `After ${n} clues you can see how your mission ends`,
    find: (n, t) => `Find object ${n} of ${t}`, here: "I found it", evidence: "What the clue tells you",
    next: "Where will you investigate next?", done: "Mission complete",
    answer: "How it turned out", collected: "Your field notes", open_end: "One more thing to wonder about",
    rate: "How did you like this adventure?", again: "New visit",
    empty: "Your clues will appear here as you collect them.",
  },
};
export const words = state => WORDS[state.prefs.mode] || WORDS.guide;

const ICONS = {
  close: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>'),
  map: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/></svg>'),
  notes: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="4" width="14" height="17"/><path d="M9 3h6v3H9zM8.5 11h7M8.5 15h7"/></svg>'),
  expand: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg>'),
  camera: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>'),
  send: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M13 6l6 6-6 6"/></svg>'),
  search: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/></svg>'),
  back: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>'),
  caution: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4L2.5 20h19z"/><path d="M12 10v4.5M12 17v.5"/></svg>'),
  out: raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h9v9M18 6L6 18"/></svg>'),
};

const logo = (extra = "") => html`<span class="logo ${extra}" role="img" aria-label="Museum Rietberg"></span>`;
const thumb = url => url ? html`<img class="thumb" src="${imageUrl(url)}" alt="" loading="lazy">` : html`<span class="thumb"></span>`;
const action = (label, name) => html`<div class="action"><button class="btn" data-action="${name}">${label}</button></div>`;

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
      <p class="muted">Ask a personal guide about the objects on display, or follow an adventure and investigate the clues yourself.</p>
      <button class="btn" data-action="setup">Start</button>
      <p class="caption muted">The adventure is fictional. Object details are drawn from Museum Rietberg’s collection and linked sources.</p>
    </div>`;
}

export function setup(state) {
  const p = state.prefs;
  const w = words(state);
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
        <h1 class="title" tabindex="-1">Your visit</h1>
        ${group("How do you want to explore?", "mode", MODES, o => o.detail)}
        ${p.mode === "guide" ? "" : group("How much time do you have?", "length", LENGTHS, o => `${o.count} objects`)}
        ${p.mode === "guide" ? "" : group("Who is visiting?", "age", AGES, o => o.detail)}
        <div>
          <label class="headline" for="interest">${w.about}</label>
          <input id="interest" name="interest" class="input" placeholder="e.g. animals, masks, music" value="${p.interest}" autocomplete="off">
          <div class="chips">${(p.mode === "guide" ? GUIDE_TOPICS : SUGGESTIONS).map(w => html`<button type="button" class="chip" data-action="suggest" data-arg="${w}">${w}</button>`)}</div>
        </div>
        <div class="action"><button class="btn" type="submit">${w.open}</button></div>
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
        <div class="side"><button class="icon-btn" data-action="leave" aria-label="${w.leave}">${ICONS.close}</button></div>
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
      ${questionCard(c.question, w.thread)}
      <p class="body-serif">${c.briefing}</p>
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
          ${floorPlan(state.plan, { from: clue.from_room, to: clue.room, visited: state.visited })}
          <ol class="steps">${(clue.steps || []).map((s, i) => html`<li><span>${i + 1}</span><span>${s}</span></li>`)}</ol>
          ${why ? html`<p class="caption muted"><b>${sure ? "Likely here" : "Our guess"} ·</b> ${noDot(why)}</p>` : ""}
        </div>` : ""}
    </div>
    ${action(words(state).here, "found")}`;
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
      ${visit.chapter ? html`<p class="body-serif">${visit.chapter}</p>` : ""}
      ${visit.guess ? guess(state, visit.guess, visit.scene) : ""}
      ${state.unlocked ? evidence(state, visit) : ""}
    </div>`;
}

/** The client's question at this object. The visitor guesses first; any answer reveals the
 *  evidence, and the right answer is marked. */
function guess(state, g, scene) {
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
  if (!done) after = html`<div class="skip"><button class="link" data-action="skip">Show me the clue</button></div>`;
  else if (state.guessed != null) {
    after = html`<p class="verdict" role="status">${state.guessed === g.answer_index ? "Your choice matches the evidence." : "See what the evidence changes."}</p>`;
  }
  return html`
    <section id="guess">
      <div class="small muted strong">${scene || "Study the clue"}</div>
      <p class="h3">${g.question}</p>
      <div class="list">${options}</div>
      ${!done && g.hint ? html`<details class="small muted"><summary>Look for a hint</summary><p>${g.hint}</p></details>` : ""}
      ${after}
    </section>`;
}

function evidence(state, visit) {
  const w = words(state);
  return html`
    <section class="stack">
      ${visit.evidence.map(e => html`
        <div class="evidence"><div class="label">${w.evidence}</div><p>${e.text}</p>${factSource(e)}</div>`)}
      <p class="body-serif">${visit.deduction}</p>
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
    ${visit.finale?.length ? html`
      <section>
        <h2 class="headline">Which clue should open your final version?</h2>
        <div class="list">${visit.finale.map(o => html`
          <button class="lead" data-action="solve" data-arg="${o.id}">
            ${thumb(o.image_url)}
            <span class="strong">${o.name}</span>
            <span class="chev" aria-hidden="true">›</span>
          </button>`)}</div>
      </section>` : ""}`;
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
      <div><div class="small muted">${w.done}</div><h1 class="title" tabindex="-1">${state.theCase.title}</h1></div>
      ${questionCard(state.theCase.question, w.thread)}
      <section>
        <h2 class="headline">${w.answer}</h2>
        <p class="body-serif">${narration}</p>
        ${e.featured ? html`<div class="evidence"><div class="label">Your featured clue</div>
          <p>${e.featured.text}</p>${factSource(e.featured)}</div>` : ""}
      </section>
      <section>
        <h2 class="headline">${w.collected}</h2>
        ${notesList(state)}
      </section>
      ${e.next_question ? questionCard(e.next_question, w.open_end) : ""}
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
      ${action(w.again, "home")}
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
      ${floorPlan(state.plan, { from: state.clue?.from_room, to, visited: state.visited, big: true })}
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
        <div class="side"><button class="icon-btn" data-action="leave" aria-label="Leave the guide">${ICONS.close}</button></div>
        <div class="mid">
          <div class="casetitle">Your guide</div>
          <div class="caption muted count">${g.seen} seen${g.interests.length ? ` · ${g.interests.slice(0, 3).join(", ")}` : ""}</div>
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
      <input class="input" name="text" placeholder="${g.atName ? "Ask about this object…" : "Ask about an object…"}" autocomplete="off" maxlength="400" ${g.busy ? raw("disabled") : ""}>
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
          ${m.read && !m.ask ? html`<p class="small muted">I see: ${m.read}</p>` : ""}
          <p>${m.ask || (m.objects.length ? "Which one is it?" : "I couldn't match that to an object on display. Try again, or find it by name.")}</p>
          <div class="picks">${m.objects.map(o => html`
            <button class="pick" data-action="at" data-arg="${o.id}" ${i < g.messages.length - 1 ? raw("disabled") : ""}>
              ${o.image_url ? html`<img src="${imageUrl(o.image_url)}" alt="" loading="lazy">` : html`<span class="img"></span>`}
              <span class="small strong">${o.name}</span>
              <span class="caption muted">Room ${o.room}</span>
            </button>`)}</div>
          <p class="small">Not there? Take a photo of the label: its inventory number finds the exact object.</p>
          ${m.ask ? "" : html`<p class="caption muted">The photo is sent once to the AI to recognise the object, and isn't stored.</p>`}
        </div>`;
    default:
      // Its questions and next stops only while it is the last thing said: not while a new question loads
      return guideAnswer(m.reply, i === g.lastAnswer && !g.busy);
  }
}

function factSource(fact) {
  return html`<div class="caption muted">${fact.url
    ? html`<a href="${safeUrl(fact.url)}" target="_blank" rel="noopener noreferrer">${fact.source}</a>`
    : fact.source}</div>`;
}

/** Facts in a row from one source share a card: a section per label ("Look closely", "Why it
 *  matters"), and facts with the same label ("Object record") a list in their section. */
function grouped(segments) {
  const out = [];
  for (const s of segments) {
    const card = out.at(-1);
    if (s.kind !== "fact") { out.push(s); continue; }
    if (card?.kind !== "card" || card.source !== s.source) {
      out.push({ kind: "card", source: s.source, url: s.url, sections: [] });
    }
    const sections = out.at(-1).sections;
    const label = s.label || "Museum context";
    if (sections.at(-1)?.label === label) sections.at(-1).texts.push(s.text);
    else sections.push({ label, texts: [s.text] });
  }
  return out;
}

/** A card of museum facts or Wikipedia background, with its source at the foot. */
function factCard(sections, source, url, background = false) {
  const [, who, rest] = String(source || "").match(/^(Museum Rietberg|Wikipedia) · (.*)$/) || [];
  const mark = who === "Museum Rietberg" ? html`<span class="source-mark logo" role="img" aria-label="Museum Rietberg"></span>`
    : who === "Wikipedia" ? html`<span class="source-mark wiki" role="img" aria-label="Wikipedia">W</span>` : "";
  const more = who === "Wikipedia" ? "Read the article on Wikipedia" : "See it in the museum’s online collection";
  return html`
    <div class="factcard ${background ? "background" : ""}">
      <div class="facthead">${mark}<span>${who ? html`${who} · ${rest}` : source}</span></div>
      ${who === "Wikipedia" ? html`<div class="caution">${ICONS.caution}
        <span>Not from the museum. Wikipedia is written by volunteers and can be wrong.</span></div>` : ""}
      ${sections.map(sec => html`
        <div class="factsec">
          <div class="factlabel">${sec.label}</div>
          ${sec.texts.length === 1 ? html`<p>${sec.texts[0]}</p>`
            : html`<ul class="record">${sec.texts.map(t => html`<li>${t}</li>`)}</ul>`}
        </div>`)}
      ${url ? html`<a class="factfoot" href="${safeUrl(url)}" target="_blank" rel="noopener noreferrer">
        <span class="source-name">${more}</span><span class="out">${ICONS.out}</span></a>` : html`<div class="factend"></div>`}
    </div>`;
}

function guideAnswer(r, latest) {
  const at = r.at;
  return html`
    <div class="msg guide" ${latest ? raw('id="latest"') : ""}>
      ${at ? html`
        <div class="at">
          ${at.image_url ? photo(at.image_url, at.name, "large") : ""}
          <h2 class="h3 strong">${at.name}</h2>
          <div class="caption muted">${[at.place, tidyDate(at.date), `Room ${at.room} · ${at.room_name}`].filter(Boolean).join(" · ")}</div>
        </div>` : ""}
      <div class="stack answer">${grouped(r.answer).map(s => s.kind === "card"
        ? factCard(s.sections, s.source, s.url)
        : s.kind === "background"
        ? factCard([{ label: "Background from Wikipedia", texts: [s.text] }], s.source, s.url, true)
        : html`<p class="body-serif">${s.text}</p>`)}</div>
      ${r.picks?.length ? recommended(r.picks) : ""}
      ${latest && r.next.length ? (r.focused ? html`
        <button class="move-on" data-action="nexts">
          <span class="thumbs">${r.next.map(n => thumb(n.image_url))}</span>
          <span><span class="strong">When you’re ready to move on</span><br>
            <span class="caption muted">${r.next.length} ${r.next.length === 1 ? "place" : "places"} to see next</span></span>
          <span class="chev" aria-hidden="true">›</span>
        </button>` : html`
        <div class="nexts">
          <h3 class="subhead">Where to start</h3>
          ${nextList(r.next)}
        </div>`) : ""}
    </div>`;
}

/** Objects the guide recommends: a card each with its photo and why it fits; a card opens the way there. */
const recommended = picks => html`
  <div class="factlabel picks-title">${picks.length === 1 ? "Go and see" : `Go and see · ${picks.length} objects`}</div>
  <div class="picks">${picks.map(n => html`
    <button class="pick" data-action="way" data-arg="${n.id}">
      ${n.image_url ? html`<img src="${imageUrl(n.image_url)}" alt="" loading="lazy">` : html`<span class="img"></span>`}
      <span class="small strong">${n.name}</span>
      ${n.why ? html`<span class="caption">${n.why}</span>` : ""}
      <span class="caption muted">Room ${n.room} · ${n.near}</span>
      <span class="pick-go">Show the way ${ICONS.send}</span>
    </button>`)}</div>`;

/** Suggested stops, one row each; a row opens the stop's sheet. */
const nextList = nexts => html`
  <div class="next-list">${nexts.map(n => html`
    <button class="next-row" data-action="way" data-arg="${n.id}">
      ${thumb(n.image_url)}
      <span><span class="strong">${n.name}</span><br><span class="caption muted">Room ${n.room} · ${n.near}</span></span>
      <span class="chev" aria-hidden="true">›</span>
    </button>`)}</div>`;

/** The suggested stops after an answer at an object. */
export function nextsSheet(nexts) {
  return nextList(nexts);
}

/** A suggested stop: why it fits, the way there, and "I'm here" once the visitor has found it. */
export function waySheet(state, n) {
  return html`
    <div class="stack">
      <div class="item">${thumb(n.image_url)}<div><h2 class="h3 strong">${n.name}</h2>
        <p class="small muted">Room ${n.room} · ${n.room_name} · ${n.near}</p></div></div>
      <p>${n.why}</p>
      ${floorPlan(state.guide.plan, { from: n.from_room, to: n.room, visited: state.visited })}
      <ol class="steps way-steps">${n.steps.map((s, i) => html`<li><span>${i + 1}</span><span>${s}</span></li>`)}</ol>
      <button class="btn" data-action="at" data-arg="${n.id}">I'm here</button>
    </div>`;
}

export function guideMapSheet(state) {
  return html`
    <div class="stack">
      <div>
        <h2 class="h3 strong">Collection floor, rooms 1–21</h2>
        <p class="small muted">China is in rooms 1–8, Japan in 9–12 and Africa in 13–21. Rooms you've seen something in are shaded</p>
      </div>
      ${floorPlan(state.guide.plan, { from: state.guide.room, visited: state.visited, big: true })}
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
        </button>`)}</div>` : html`<p class="muted">No object on display matches that.</p>`) : ""}
    </form>`;
}
