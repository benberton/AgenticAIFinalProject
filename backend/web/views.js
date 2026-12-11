// The screens, as markup. Each view is a function of the app state and returns markup made
// with `html`, which escapes every value from the server. Buttons say what they do with
// data-action (and data-arg); app.js handles the clicks.

import { floorPlan } from "./floorplan.js";
import { html, imageUrl, raw, safeUrl, tidyDate } from "./util.js";

export const MODES = [
  { id: "guide", title: "Personal Guide", detail: "Ask questions and find objects that interest you" },
  { id: "adventure", title: "Adventure", detail: "Follow a story and solve riddles to help along the way" },
];
export const LENGTHS = [
  { id: "short", title: "About 30 minutes", count: 3 },
  { id: "medium", title: "About an hour", count: 5 },
  { id: "long", title: "Two hours or more", count: 8 },
];
export const AGES = [
  { id: "child", title: "Curious Kids", detail: "Around 6–11 · Spot details and discover surprises" },
  { id: "teen", title: "Teen Investigators", detail: "Around 12–17 · Connect clues and test your ideas" },
  { id: "adult", title: "Adult Investigators", detail: "Around 18+ · Dig into history and context" },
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
    about: "What are you interested in? (required)", open: "Start the adventure",
    leave: "Leave adventure", notes: "Field notes", found: "stops completed",
    done: "Adventure complete", answer: "How it turned out", rate: "How did you like this adventure?", again: "New visit",
    empty: "Your field notes will appear here after you answer the first question.",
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
const pickImage = url => url ? html`<img src="${imageUrl(url)}" alt="" loading="lazy">` : html`<span class="img"></span>`;
const action = (label, name) => html`<div class="action"><button class="btn" data-action="${name}">${label}</button></div>`;

/** A museum photo. Tapping it opens the whole photo full screen. */
const photo = (url, alt, kind = "") => html`
  <button class="photo ${kind}" data-action="expand" data-arg="${imageUrl(url)}" aria-label="${alt}: show full screen">
    <img src="${imageUrl(url)}" alt="${alt}">
    <span class="expand-hint" aria-hidden="true">${ICONS.expand}</span>
  </button>`;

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
          <input id="interest" name="interest" class="input" placeholder="e.g. animals, masks, music" value="${p.interest}" autocomplete="off" ${p.mode === "adventure" ? raw("required") : ""}>
          <div class="chips">${(p.mode === "guide" ? GUIDE_TOPICS : SUGGESTIONS).map(w => html`<button type="button" class="chip" data-action="suggest" data-arg="${w}">${w}</button>`)}</div>
        </div>
        <div class="action"><button class="btn" type="submit" ${p.mode === "adventure" && !p.interest.trim() ? raw("disabled") : ""}>${w.open}</button></div>
      </form>
    </div>`;
}

// ---------------------------------------------------------------- the adventure

function visitHeader(title, caption, leave, controls) {
  return html`
    <header class="storyhead">
      <div class="col row">
        <div class="side"><button class="exit-btn" data-action="leave" aria-label="${leave}">${ICONS.close}<span aria-hidden="true">Exit</span></button></div>
        <div class="mid">
          <div class="casetitle">${title}</div>
          <div class="caption muted count">${caption}</div>
        </div>
        <div class="side end">${controls}</div>
      </div>
    </header>`;
}

export function story(state) {
  const w = words(state);
  return html`
    ${visitHeader(state.adventure?.title || "Adventure",
      `${state.notes.length} of ${objectCount(state)} ${w.found}`, w.leave, html`
        <button class="icon-btn" data-action="map" aria-label="Floor plan" ${state.plan ? "" : raw("disabled")}>${ICONS.map}</button>
        <button class="icon-btn" data-action="notes" aria-label="${w.notes}">${ICONS.notes}</button>`)}
    <div class="col chat" aria-live="polite">
      ${state.log || []}${storyStep(state)}
      ${(state.guide?.messages || []).map((m, i) => message(m, i, state.guide, true))}
    </div>
    ${state.atId ? composer(state.guide, "Ask about this object…") : ""}`;
}

/** What has already happened in the adventure, kept above the current step like a chat. Its
 *  buttons no longer act (see app.js); photos still open and links still work. */
export const pastStep = (state, messages) => html`<div class="past">${storyStep(state)}${messages.map((m, i) => message(m, i, state.guide, true))}</div>`;

/** The question box under a conversation: a photo to find an object, or a question about it. */
function composer(g, placeholder) {
  return html`
    <form class="col composer" data-form="ask">
      ${g.photoAvailable && !(g.messages || []).some(m => m.kind === "pick")
        ? html`<p class="caption muted composer-tip">Tip: photograph an object's label to find it exactly.</p>` : ""}
      <label class="icon-btn camera" aria-label="Take or choose a photo of an object or its label" title="${g.photoAvailable ? "Find by photo" : "Photo lookup requires a configured model"}">
        ${ICONS.camera}<input type="file" accept="image/*" data-photo hidden ${g.photoAvailable ? "" : raw("disabled")}>
      </label>
      <input class="input" name="text" placeholder="${placeholder}" autocomplete="off" maxlength="400" ${g.busy ? raw("disabled") : ""}>
      <button class="icon-btn send" type="submit" aria-label="Send" ${g.busy ? raw("disabled") : ""}>${ICONS.send}</button>
    </form>`;
}

function storyStep(state) {
  switch (state.step.kind) {
    case "loading":
      return html`<div class="msg guide pending" role="status"><div class="spinner"></div>
        <span class="small muted">${state.step.message}</span></div>`;
    case "failed":
      return html`<div class="msg guide" role="alert"><p>${state.step.message}</p>
        <button class="link strong" data-action="retry">Try again</button></div>`;
    case "briefing":
      return html`<div class="msg guide stack">
        <h1 class="title" tabindex="-1">${state.adventure.title}</h1>
        ${state.adventure.briefing.split("\n\n").map(p => html`<p class="body-serif">${p}</p>`)}
        <div class="nexts">
          <h2 class="subhead">Where to start</h2>
          ${nextList([state.adventure.first], "adventure-way")}
        </div>
      </div>`;
    case "chapter": {
      const { scene, next } = state.step;
      return html`
        <section class="msg guide stack">
          ${storyParagraphs(scene)}
          ${next ? html`<div class="nexts">
            <h2 class="subhead">Next stop</h2>
            ${nextList([next], "adventure-way")}
          </div>` : action("Read the ending", "read-ending")}
        </section>`;
    }
    case "at": {
      const { object, visit } = state.step;
      return html`
        ${stopCard(object, visit.about, html`
          ${visit.scene ? html`<div class="stack adventure-scene">${storyParagraphs(visit.scene)}</div>` : ""}
          ${guess(state, visit.guess)}
          ${state.unlocked ? action("Continue the story", "continue-story") : ""}`)}`;
    }
  }
}

/** An adventure stop's object with its facts, and whatever follows them at that stop. */
const stopCard = (object, facts, more = "") => html`
  <article class="msg guide adventure-stop" aria-label="${object.name}">
    ${objectFrame(object, true)}${answerContent(facts)}${more}
  </article>`;

function storyParagraphs(text) {
  return text.split(/\n\s*\n/).map(p => html`<p class="body-serif">${p}</p>`);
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
      <h2 class="h3">${g.question}</h2>
      ${!done && hint ? html`<p role="status" class="verdict">${wrong.length ? "Try again. " : ""}<b>Hint</b> ${hint}</p>` : ""}
      <div class="list">${options}</div>
      ${done
        ? html`<p class="verdict" role="status">${state.guessed == null ? "That’s the answer." : "You got it."}</p>`
        : html`<div class="skip">${hint
          ? html`<button class="link" data-action="answer">Reveal the answer</button>`
          : html`<button class="link" data-action="hint">Get a hint</button>`}</div>`}
    </section>`;
}

// ---------------------------------------------------------------- the end

export function ending(state) {
  const e = state.ending;
  const w = words(state);
  const narration = e.narration.map((s, i) =>
    html`${i ? " " : ""}${s.kind === "fact" ? html`<span class="fact">${s.text}</span>` : s.text}`);
  return html`
    <div class="col stack page">
      <div><div class="small muted">${w.done}</div><h1 class="title" tabindex="-1">${state.adventure.title}</h1></div>
      <section>
        <h2 class="headline">${w.answer}</h2>
        <p class="body-serif">${narration}</p>
      </section>
      <section class="stack">
        <h2 class="headline">Today you discovered</h2>
        ${state.notes.map(n => stopCard(n.object, n.facts))}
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
      ${n.facts.map(fact => html`<p class="note-ev">${fact.text}</p>`)}
    </div>`);
}

// ---------------------------------------------------------------- sheets

export function notesSheet(state) {
  return state.notes.length ? notesList(state) : html`<p class="muted">${words(state).empty}</p>`;
}

// ---------------------------------------------------------------- the guide

/** One conversation: the visitor's words, the guide's answers with next stops, photo matches. */
export function guide(state) {
  const g = state.guide;
  return html`
    ${visitHeader("Your guide", `${g.seen} seen${g.interests.length ? ` · ${g.interests.slice(0, 3).join(", ")}` : ""}`,
      "Leave the guide", html`
        <button class="icon-btn" data-action="guide-map" aria-label="Floor plan" ${g.plan ? "" : raw("disabled")}>${ICONS.map}</button>
        <button class="icon-btn" data-action="find" aria-label="Find an object by name">${ICONS.search}</button>`)}
    <div class="col chat" aria-live="polite">
      <h1 class="sr-only" tabindex="-1">Your guide</h1>
      ${g.messages.map((m, i) => message(m, i, g))}
    </div>
    ${composer(g, g.atName ? "Ask about this object…" : "Ask about an object…")}`;
}

function message(m, i, g, inStory = false) {
  switch (m.kind) {
    case "you":
      return html`<div class="msg you">${m.text}</div>`;
    case "pending":
      return html`<div class="msg guide pending" role="status"><div class="spinner"></div><span class="small muted">${m.text}</span></div>`;
    case "failed":
      return html`<div class="msg guide" role="alert"><p>${m.text}</p><button class="link strong" data-action="guide-retry">Try again</button></div>`;
    case "room": {
      const latest = i === g.messages.length - 1;
      return html`
        <div class="msg guide">
          ${m.read ? html`<p class="small muted">I see: ${m.read}</p>` : ""}
          <p>Which room are you in? Then I can compare your photo with the objects around you.</p>
          <form class="find-row" data-form="room">
            <select class="input" name="room" aria-label="Your room" ${latest ? "" : raw("disabled")}>
              ${m.rooms.map(r => html`<option value="${r.id}" ${r.id === g.room ? raw("selected") : ""}>Room ${r.id} · ${r.name}</option>`)}
            </select>
            <button class="btn small" type="submit" ${latest ? "" : raw("disabled")}>Look here</button>
          </form>
          <button class="link" data-action="photo-anywhere" ${latest ? "" : raw("disabled")}>I'm not sure</button>
        </div>`;
    }
    case "pick":
      return html`
        <div class="msg guide">
          ${m.read && !m.ask ? html`<p class="small muted">I see: ${m.read}</p>` : ""}
          <p>${m.ask || (m.objects.length ? "Which one is it?" : "I couldn't match that to an object on display. Try a photo of its label, or find it by name.")}</p>
          <div class="picks">${m.objects.map(o => html`
            <button class="pick" data-action="at" data-arg="${o.id}" ${i < g.messages.length - 1 ? raw("disabled") : ""}>
              ${pickImage(o.image_url)}
              <span class="small strong">${o.name}</span>
              <span class="caption muted">Room ${o.room}</span>
            </button>`)}</div>
          <p class="small">Not there? Take a photo of the label: its inventory number finds the exact object.</p>
          ${m.ask ? "" : html`<p class="caption muted">The photo is sent once to the AI to recognise the object, and isn't stored.</p>`}
        </div>`;
    default:
      // Next stops only on the newest answer, and not while another question loads. In an
      // adventure the story leads the way, so an answer comes without the guide's next stops.
      return guideAnswer(inStory ? { ...m.reply, at: null, picks: [], next: [] } : m.reply, i === g.lastAnswer && !g.busy);
  }
}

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
  const more = who === "Wikipedia" ? "Read the article on Wikipedia"
    : who === "Museum Rietberg" ? "See it in the museum’s online collection" : "Read the source";
  return html`
    <div class="factcard ${background ? "background" : ""}">
      <div class="facthead">${mark}<span>${who ? html`${who} · ${rest}` : source}</span></div>
      ${who === "Wikipedia" ? html`<div class="caution">${ICONS.caution}
        <span>Not checked by the museum, may contain errors</span></div>` : ""}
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

function objectFrame(object, withMaterial = false) {
  return html`
    <div class="at">
      ${object.image_url ? photo(object.image_url, object.name, "large") : ""}
      <h2 class="h3 strong" tabindex="-1">${object.name}</h2>
      <div class="caption muted">${[object.place, tidyDate(object.date), withMaterial && object.material,
        object.room ? `Room ${object.room} · ${object.room_name}` : ""].filter(Boolean).join(" · ")}</div>
    </div>`;
}

function answerContent(answer) {
  return html`<div class="stack answer">${grouped(answer).map(s => s.kind === "card"
    ? factCard(s.sections, s.source, s.url)
    : s.kind === "background"
    ? factCard([{ label: "Background from Wikipedia", texts: [s.text] }], s.source, s.url, true)
    : html`<p class="body-serif">${s.text}</p>`)}</div>`;
}

function moveOn(nexts) {
  return html`
    <button class="move-on" data-action="nexts">
      <span class="thumbs">${nexts.map(n => thumb(n.image_url))}</span>
      <span><span class="strong">When you’re ready to move on</span><br>
        <span class="caption muted">${nexts.length} ${nexts.length === 1 ? "place" : "places"} to see next</span></span>
      <span class="chev" aria-hidden="true">›</span>
    </button>`;
}

function guideAnswer(r, latest) {
  return html`
    <div class="msg guide">
      ${r.at ? objectFrame(r.at) : ""}
      ${answerContent(r.answer)}
      ${r.picks?.length ? recommended(r.picks) : ""}
      ${latest && r.next.length ? (r.focused ? moveOn(r.next) : html`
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
      ${pickImage(n.image_url)}
      <span class="small strong">${n.name}</span>
      ${n.why ? html`<span class="caption">${n.why}</span>` : ""}
      <span class="caption muted">Room ${n.room} · ${n.near}</span>
      <span class="pick-go">Show the way ${ICONS.send}</span>
    </button>`)}</div>`;

/** Suggested stops, one row each; a row opens the stop's sheet. */
const nextList = (nexts, action = "way") => html`
  <div class="next-list">${nexts.map(n => html`
    <button class="next-row" data-action="${action}" data-arg="${n.id}">
      ${thumb(n.image_url)}
      <span><span class="strong">${n.name}</span><br><span class="caption muted">Room ${n.room} · ${n.near}</span></span>
      <span class="chev" aria-hidden="true">›</span>
    </button>`)}</div>`;

/** The suggested stops after an answer at an object. */
export const nextsSheet = nexts => nextList(nexts);

/** A suggested stop: why it fits, the way there, and "I'm here" once the visitor has found it. */
export function waySheet(plan, visited, n, arrivalAction = "at") {
  return html`
    <div class="stack">
      <div class="item">${thumb(n.image_url)}<div><h2 class="h3 strong">${n.name}</h2>
        <p class="small muted">Room ${n.room} · ${n.room_name} · ${n.near}</p></div></div>
      <p>${n.why}</p>
      ${floorPlan(plan, { from: n.from_room, to: n.room, visited })}
      <ol class="steps way-steps">${n.steps.map((s, i) => html`<li><span>${i + 1}</span><span>${s}</span></li>`)}</ol>
      <button class="btn" data-action="${arrivalAction}" data-arg="${n.id}">I'm here</button>
    </div>`;
}

export function visitMapSheet(plan, room, visited) {
  return html`
    <div class="stack">
      <div>
        <h2 class="h3 strong">Collection floor, rooms 1–21</h2>
        <p class="small muted">China is in rooms 1–8, Japan in 9–12 and Africa in 13–21. Rooms you've seen something in are shaded</p>
      </div>
      ${floorPlan(plan, { from: room, visited, big: true })}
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
