// The web version of the StoryAgent app. Same steps as the iPhone app (StoryAgent/GameModel.swift):
// welcome -> setup -> story (briefing, find, at the object) -> end. It talks to the same story
// server, which serves this page: POST /story/start, /story/arrive, /story/clue, /story/end.

const LENGTHS = [
  { id: "short", title: "About 30 minutes", count: 3 },
  { id: "medium", title: "About an hour", count: 5 },
  { id: "long", title: "Two hours or more", count: 8 },
];
const AGES = [
  { id: "child", title: "Under 12", detail: "Gentle and playful" },
  { id: "teen", title: "12 to 17", detail: "Adventurous, with puzzles" },
  { id: "adult", title: "Adult", detail: "Richer detail and history" },
];
const SUGGESTIONS = ["Animals", "Masks", "Dragons", "Music", "Gold", "Spoons"];

const app = document.getElementById("app");
const sheet = document.getElementById("sheet");

let state;
function reset() {
  state = {
    screen: "welcome",
    prefs: { length: "short", age: null, interest: "" },
    step: null,            // {kind: "loading"|"briefing"|"find"|"at"|"failed", ...}
    session: null, theCase: null, plan: null, firstClue: null, clue: null,
    notes: [], visited: new Set(), guessed: null, unlocked: false, ending: null, rating: 0, retry: null,
  };
}
reset();

const target = () => LENGTHS.find(l => l.id === state.prefs.length).count;

// ---------------------------------------------------------------- helpers

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const noDot = s => (s || "").replace(/\.$/, "");
const html = (strings, ...values) => strings.reduce((out, s, i) => out + s + (i < values.length ? values[i] : ""), "");

/** "1975 (1975–1975)" -> "1975": drop a range that only repeats the date. */
function tidyDate(d) {
  const m = /^(.*?)\s*\((.+)–(.+)\)$/.exec(d || "");
  return m && m[2] === m[3] && m[1] === m[2] ? m[1] : (d || "");
}

const ICONS = {
  close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  map: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/></svg>',
  notes: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><rect x="5" y="4" width="14" height="17"/><path d="M9 3h6v3H9zM8.5 11h7M8.5 15h7"/></svg>',
  back: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M15 5l-7 7 7 7"/></svg>',
};

async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

/** Shows a loading step while the story server works; on failure, a step to try again. */
async function run(message, again, work) {
  state.screen = state.screen === "end" ? "end" : "story";
  state.step = { kind: "loading", message };
  state.retry = again;
  render();
  try {
    await work();
  } catch (e) {
    console.error(e);
    state.step = { kind: "failed", message: "The story server didn't answer. Check that it's running, then try again." };
  }
  render();
}

// ---------------------------------------------------------------- actions

function beginStory() {
  const prefs = state.prefs;
  reset();
  state.prefs = prefs;
  run("Writing your case", beginStory, async () => {
    const r = await post("/story/start", { interest: prefs.interest.trim(), age: prefs.age || "", count: target() });
    state.session = r.session;
    state.theCase = { title: r.title, question: r.question, briefing: r.briefing };
    state.plan = r.exhibition;
    state.firstClue = r.clue;
    state.step = { kind: "briefing" };
  });
}

function present(clue) {
  state.clue = clue;
  state.step = { kind: "find", clue };
  render();
}

function foundIt() {
  const clue = state.clue;
  if (clue.room) state.visited.add(clue.room);
  const isLast = state.notes.length + 1 >= target();
  run("Opening the case file", foundIt, async () => {
    const r = await post("/story/arrive", { session: state.session, object: clue.object.id, is_last: isLast });
    state.notes.push({ object: clue.object, evidence: r.evidence });
    state.guessed = null;
    state.unlocked = !r.guess;
    state.step = { kind: "at", object: clue.object, visit: r };
  });
}

function follow(objectID) {
  run("Following the lead", () => follow(objectID), async () => {
    const r = await post("/story/clue", { session: state.session, object: objectID });
    state.clue = r.clue;
    state.step = { kind: "find", clue: r.clue };
  });
}

function closeCase() {
  run("Solving the case", closeCase, async () => {
    state.ending = await post("/story/end", { session: state.session });
    state.screen = "end";
  });
}

function leave() {
  if (state.screen === "story" && !confirm("Leave this case? Your evidence will be lost.")) return;
  reset();
  render();
}

// ---------------------------------------------------------------- screens

function render() {
  const screens = { welcome: welcomeView, setup: setupView, story: storyView, end: endView };
  app.innerHTML = screens[state.screen]();
  bind();
}

function welcomeView() {
  return html`
    <div class="banner">
      <img src="museum-smaragd.jpg" alt="The Smaragd, the glass entrance pavilion of Museum Rietberg">
      <span class="logo white" role="img" aria-label="Museum Rietberg"></span>
    </div>
    <div class="credit">Photo: Andreas Praefcke, CC BY 3.0</div>
    <div class="col" style="padding-top:32px; padding-bottom:24px">
      <h1 class="title">Solve a case on the Smaragd floor</h1>
      <p class="muted" style="margin:16px 0 40px">Pick a topic and get a case to solve. It leads you from China to Japan to Africa: follow the clues to real objects and collect evidence from the museum's own records. Three objects take about 30 minutes.</p>
      <button class="btn" data-do="setup">Start</button>
      <p class="caption muted" style="margin-top:14px">The case is written by AI. The evidence is quoted from Museum Rietberg's records.</p>
    </div>`;
}

function setupView() {
  const p = state.prefs;
  const group = (title, name, items, detail) => html`
    <div>
      <h2 class="headline" style="margin-bottom:10px">${title}</h2>
      <div class="options" role="radiogroup" aria-label="${esc(title)}">
        ${items.map(o => html`
          <button class="option" role="radio" aria-checked="${p[name] === o.id}" data-pick="${name}" data-value="${o.id}">
            <span>${esc(o.title)}</span><span class="detail">${esc(detail(o))}</span><span class="radio"></span>
          </button>`).join("")}
      </div>
    </div>`;
  return html`
    <div class="col">
      <div class="topbar">
        <button class="link" data-do="welcome" style="color:var(--ink);display:flex;gap:4px;align-items:center">${ICONS.back} Back</button>
        <span class="logo" style="height:16px" role="img" aria-label="Museum Rietberg"></span>
      </div>
      <div class="stack" style="padding:16px 0 8px">
        <h1 class="title">Your case</h1>
        ${group("How much time do you have?", "length", LENGTHS, o => `${o.count} objects`)}
        ${group("Who is playing?", "age", AGES, o => o.detail)}
        <div>
          <label class="headline" for="interest" style="display:block;margin-bottom:10px">What should the case be about?</label>
          <input id="interest" class="input" placeholder="e.g. animals, masks, music" value="${esc(p.interest)}" autocomplete="off">
          <div class="chips">${SUGGESTIONS.map(w => `<button class="chip" data-chip="${w}">${w}</button>`).join("")}</div>
        </div>
      </div>
      <div class="action"><button class="btn" data-do="begin">Open the case</button></div>
    </div>`;
}

function storyView() {
  const found = state.notes.length, total = target();
  const searching = state.step.kind === "find";
  const bars = Array.from({ length: total }, (_, i) =>
    `<span class="${i < found ? "done" : i === found && searching ? "now" : ""}"></span>`).join("");
  return html`
    <header class="storyhead">
      <div class="col" style="padding:0 12px">
        <div class="row">
          <div class="side"><button class="icon-btn" data-do="leave" aria-label="Leave case">${ICONS.close}</button></div>
          <div class="mid">
            <div>${esc(state.theCase?.title || "Your case")}</div>
            <div class="caption muted" style="font-variant-numeric:tabular-nums">${found} of ${total} objects found</div>
          </div>
          <div class="side" style="justify-content:flex-end">
            <button class="icon-btn" data-do="map" aria-label="Floor plan" ${state.plan ? "" : "disabled"}>${ICONS.map}</button>
            <button class="icon-btn" data-do="notes" aria-label="Case notes">${ICONS.notes}</button>
          </div>
        </div>
      </div>
      <div class="col" style="padding:0"><div class="progress">${bars}</div></div>
    </header>
    <div class="col">${stepView()}</div>`;
}

function stepView() {
  const s = state.step;
  if (s.kind === "loading") return `<div class="center"><div><div class="spinner"></div><div class="small muted">${esc(s.message)}</div></div></div>`;
  if (s.kind === "failed") return `<div class="center"><div><p>${esc(s.message)}</p><button class="btn" data-do="retry">Try again</button></div></div>`;
  if (s.kind === "briefing") return briefingView();
  if (s.kind === "find") return findView(s.clue);
  return atObjectView(s.object, s.visit);
}

function questionCard(q, label = "The question") {
  return `<div class="quote"><div class="label">${esc(label)}</div><p class="h2" style="font-size:22px;margin-top:8px">${esc(q)}</p></div>`;
}

function briefingView() {
  const c = state.theCase;
  return html`
    <div class="stack" style="padding:24px 0">
      <div><div class="small muted">New case</div><h1 class="title" style="margin-top:8px">${esc(c.title)}</h1></div>
      ${questionCard(c.question)}
      <p class="body-serif" style="margin-bottom:0">${esc(c.briefing)}</p>
      <div>
        <h2 class="headline" style="margin-bottom:12px">How it works</h2>
        <ol class="steps">
          <li><span class="num">1</span>Follow the clue and the map to an object</li>
          <li><span class="num">2</span>Look closely and collect the evidence</li>
          <li><span class="num">3</span>Pick your next lead</li>
        </ol>
        <p class="small muted">After ${target()} objects, you solve the case</p>
      </div>
    </div>
    <div class="action"><button class="btn" data-do="search">Start the search</button></div>`;
}

function findView(clue) {
  const o = clue.object;
  const placement = clue.placement;
  return html`
    <div class="stack" style="padding:24px 0">
      <div>
        <div class="small muted">Find object ${state.notes.length + 1} of ${target()}</div>
        <p class="h3" style="margin-top:8px">${esc(clue.text)}</p>
      </div>
      ${o.image_url ? html`
        <div>
          <div class="photo closeup" id="closeup" style="height:220px"><img src="${esc(o.image_url)}" alt="A close-up of the object to find"></div>
          <div style="display:flex;justify-content:space-between;margin-top:8px" class="caption">
            <span class="muted" id="closeup-label">A close-up of it</span>
            <button class="link caption" style="color:var(--ink);font-weight:500" data-do="whole">Show the whole object</button>
          </div>
        </div>` : ""}
      ${state.plan && clue.room ? html`
        <div class="card stack" style="--gap:16px">
          <h2 class="headline">Room ${clue.room}${clue.room_name ? " · " + esc(clue.room_name) : ""}</h2>
          ${floorPlan({ from: clue.from_room, to: clue.room, frame: "route" })}
          <ol class="steps way">${(clue.steps || []).map((st, i) => `<li><span>${i + 1}</span><span>${esc(st)}</span></li>`).join("")}</ol>
          ${placement?.why ? `<p class="caption muted" style="margin:0"><b style="font-weight:500">${placement.evidence === "room text" ? "Likely here" : "Our guess"} ·</b> ${esc(noDot(placement.why))}</p>` : ""}
        </div>` : ""}
    </div>
    <div class="action"><button class="btn" data-do="found">I found it</button></div>`;
}

function atObjectView(o, v) {
  const g = v.guess;
  const meta = [o.place, tidyDate(o.date)].filter(Boolean).join(" · ");
  let guess = "";
  if (g) {
    const done = state.unlocked;
    const opts = g.options.map((opt, i) => {
      if (!done) return `<button class="btn-line" data-guess="${i}">${esc(opt)}</button>`;
      const right = i === g.answer_index, chosen = i === state.guessed;
      return `<div class="opt-done ${right ? "right" : chosen ? "wrong" : ""}"><span class="mark">${right ? "✓" : chosen ? "✕" : ""}</span><span>${esc(opt)}</span></div>`;
    }).join("");
    const after = done && state.guessed != null
      ? `<p style="font-weight:500;margin:16px 0 0">${state.guessed === g.answer_index ? "Right. Here is the evidence" : "Not quite. Here is what the records say"}</p>`
      : !done ? `<div style="text-align:right;margin-top:12px"><button class="link" data-do="skip">Skip to the evidence</button></div>` : "";
    guess = html`
      <div id="guess">
        <div class="small muted" style="font-weight:500">${done ? "Your guess" : "Make a guess"}</div>
        <p class="h3" style="margin:6px 0 12px">${esc(g.question)}</p>
        <div class="options-list">${opts}</div>
        ${after}
      </div>`;
  }
  let evidence = "";
  if (state.unlocked) {
    evidence = html`
      <div class="stack" style="--x:0">
        ${v.evidence.map(e => `<div class="evidence"><div class="label">Evidence</div><p>${esc(e.text)}</p><div class="caption muted">${esc(e.source)}</div></div>`).join("")}
        <p class="body-serif" style="margin-bottom:0">${esc(v.deduction)}</p>
      </div>
      ${v.choices.length ? html`
        <div>
          <h2 class="headline" style="margin-bottom:12px">Pick your next lead</h2>
          <div class="options-list">${v.choices.map(c => html`
            <button class="lead" data-lead="${esc(c.object)}">
              ${c.image_url ? `<img class="thumb" src="${esc(c.image_url)}" alt="">` : `<span class="thumb"></span>`}
              <span><span class="t">${esc(noDot(c.text))}</span><br><span class="caption muted">${esc(c.where)}</span></span>
              <span class="chev">›</span>
            </button>`).join("")}</div>
        </div>` : ""}`;
  }
  return html`
    <div class="stack" style="padding:24px 0">
      <div>
        ${o.image_url ? `<div class="photo" style="height:300px"><img src="${esc(o.image_url)}" alt="${esc(o.name)}"></div>` : ""}
        <h1 class="h2" style="margin-top:12px">${esc(o.name)}</h1>
        <div class="small muted">${esc(meta)}</div>
      </div>
      ${guess}
      ${evidence}
    </div>
    ${state.unlocked && !v.choices.length ? `<div class="action"><button class="btn" data-do="close">Solve the case</button></div>` : ""}`;
}

function endView() {
  const e = state.ending, c = state.theCase, x = e.explore;
  const narration = e.narration.map(s => s.kind === "fact" ? `<span class="fact">${esc(s.text)}</span>` : esc(s.text)).join(" ");
  return html`
    <div class="col stack" style="padding-top:24px;padding-bottom:8px">
      <div><div class="small muted">Case closed</div><h1 class="title" style="margin-top:8px">${esc(c.title)}</h1></div>
      ${questionCard(c.question)}
      <div>
        <h2 class="headline">The answer</h2>
        <p class="body-serif">${narration}</p>
        <p class="caption muted" style="margin:0">Text in rust quotes the museum's records.</p>
      </div>
      <div>
        <h2 class="headline">Your evidence</h2>
        ${notesList()}
      </div>
      ${e.next_question ? questionCard(e.next_question, "Still open") : ""}
      <div>
        <h2 class="headline" style="margin-bottom:12px">Keep exploring</h2>
        ${x.still_to_discover.length ? html`
          <p class="small muted">These fit your topic too</p>
          <div class="options-list">${x.still_to_discover.map(s => html`
            <div style="display:flex;gap:12px;align-items:center">
              ${s.image_url ? `<img class="thumb" src="${esc(s.image_url)}" alt="">` : `<span class="thumb"></span>`}
              <div><div class="serif">${esc(s.name)}</div><div class="caption muted">${esc(s.where)}</div></div>
            </div>`).join("")}</div>` : ""}
        ${x.rooms_not_visited.length ? html`
          <p class="small" style="font-weight:500;margin:20px 0 4px">Rooms nearby you haven't seen yet</p>
          ${x.rooms_not_visited.map(r => `<div class="small muted">Room ${r.room} · ${esc(r.name)}</div>`).join("")}` : ""}
        ${x.found.length ? html`
          <p class="small" style="font-weight:500;margin:20px 0 8px">Read more in the museum's online collection</p>
          ${x.found.map(f => `<div class="small" style="margin-top:6px"><a href="${esc(f.url)}" target="_blank" rel="noopener">↗ ${esc(f.name)}</a></div>`).join("")}` : ""}
      </div>
      <div>
        <h2 class="headline">How did you like this case?</h2>
        <div class="stars">${[1, 2, 3, 4, 5].map(n => `<button data-star="${n}" class="${n <= state.rating ? "on" : ""}" aria-label="${n} star${n > 1 ? "s" : ""}">${n <= state.rating ? "★" : "☆"}</button>`).join("")}</div>
      </div>
      <div class="action"><button class="btn" data-do="new">New case</button></div>
    </div>`;
}

function notesList() {
  return state.notes.map((n, i) => html`
    <div style="margin-top:20px">
      <div style="display:flex;gap:12px;align-items:center">
        ${n.object.image_url ? `<img class="thumb" src="${esc(n.object.image_url)}" alt="">` : `<span class="thumb"></span>`}
        <div><div class="caption muted">Object ${i + 1}</div><div class="serif" style="font-weight:500">${esc(n.object.name)}</div></div>
      </div>
      ${n.evidence.map(e => `<p class="note-ev">${esc(e.text)}</p>`).join("")}
    </div>`).join("");
}

// ---------------------------------------------------------------- sheets

function openSheet(title, body) {
  sheet.innerHTML = `<div class="sheethead"><span>${esc(title)}</span><button data-sheet="close">Done</button></div><div class="sheetbody">${body}</div>`;
  sheet.querySelector("[data-sheet=close]").onclick = () => sheet.close();
  sheet.showModal();
}
sheet.addEventListener("click", e => { if (e.target === sheet) sheet.close(); });

function mapSheet() {
  const to = state.step?.kind === "find" ? state.clue?.room : null;
  const rooms = state.plan.rooms.filter(r => r.story).sort((a, b) => a.id - b.id);
  openSheet("Floor plan", html`
    <div class="stack">
      <div>
        <h2 class="h3" style="font-weight:500">Collection floor, rooms 1–21</h2>
        <p class="small muted" style="margin:4px 0 0">Smaragd, level −1. You arrive by the stairs in Room 1. China is in rooms 1–8, Japan in 9–12 and Africa in 13–21</p>
      </div>
      ${floorPlan({ from: state.clue?.from_room, to, frame: "wing", big: true })}
      <div class="legend">
        <span><i style="background:var(--ink);border-radius:50%"></i>You</span>
        <span><i style="background:var(--rust-soft);border:2px solid var(--rust)"></i>Next room</span>
        <span><i style="background:var(--visited);border:1px solid var(--ink)"></i>Visited</span>
      </div>
      <div style="border-top:1px solid var(--line);padding-top:20px">
        ${rooms.map(r => html`
          <div class="roomrow">
            <b style="color:${r.id === to ? "var(--rust)" : "inherit"}">${r.id}</b>
            <div>
              <div class="serif" style="font-weight:500;color:${r.id === to ? "var(--rust)" : "inherit"}">${esc(r.name)}${r.id === to ? ' <span class="label">Next</span>' : state.visited.has(r.id) ? ' <span class="muted caption">✓</span>' : ""}</div>
              <div class="small muted">${esc(r.intro)}</div>
            </div>
          </div>`).join("")}
      </div>
      <p class="caption muted">${esc(state.plan.note)}</p>
    </div>`);
}

function notesSheet() {
  openSheet("Case notes", html`
    ${state.theCase ? questionCard(state.theCase.question) : ""}
    ${state.notes.length ? notesList() : `<p class="muted">No evidence yet. Find the first object to start your case notes.</p>`}`);
}

// ---------------------------------------------------------------- floor plan

/** The rooms on the shortest way from one room to another, and the doors between them. */
function path(plan, start, goal) {
  const prev = new Map(), queue = [start], seen = new Set([start]);
  while (queue.length) {
    const room = queue.shift();
    if (room === goal) break;
    for (const d of plan.doors) {
      if (d.a !== room && d.b !== room) continue;
      const next = d.a === room ? d.b : d.a;
      if (!seen.has(next)) { seen.add(next); prev.set(next, [room, d]); queue.push(next); }
    }
  }
  const rooms = [goal], doors = [];
  let room = goal;
  while (prev.has(room)) {
    const [from, d] = prev.get(room);
    doors.unshift([d.x, d.y]); rooms.unshift(from); room = from;
  }
  return { rooms, doors };
}

const union = rects => rects.reduce((u, r) => !u ? { ...r } : {
  x: Math.min(u.x, r.x), y: Math.min(u.y, r.y),
  w: Math.max(u.x + u.w, r.x + r.w) - Math.min(u.x, r.x), h: Math.max(u.y + u.h, r.y + r.h) - Math.min(u.y, r.y),
}, null);
const inset = (r, d) => ({ x: r.x - d, y: r.y - d, w: r.w + 2 * d, h: r.h + 2 * d });

/** The collection floor from above, as SVG: rooms with objects in ink, the rest in pencil,
 *  the way to the next room in rust. Same drawing as FloorPlanView in the iPhone app. */
function floorPlan({ from, to, frame, big }) {
  const plan = state.plan;
  const room = id => plan.rooms.find(r => r.id === id);
  const story = plan.rooms.filter(r => r.story);
  const startRoom = from ?? plan.entrance.room;
  const route = to ? path(plan, startRoom, to) : { rooms: [startRoom], doors: [] };
  const wing = inset(union([...story, room(plan.entrance.room)]), 1);
  let b = wing;
  if (frame === "route" && to) {
    const r = union(route.rooms.map(room).filter(Boolean));
    if (r) b = inset(r, route.rooms.length === 1 ? 4 : 1.5);
  }
  const px = big ? 640 : 560;                 // about how wide the plan is drawn
  const u = b.w / px;                         // plan units per screen pixel
  const fill = r => r.id === to ? "var(--rust-soft)" : state.visited.has(r.id) ? "var(--visited)" : "var(--card)";
  const rect = (r, attrs) => `<rect x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" ${attrs}/>`;

  let svg = "";
  for (const r of plan.rooms.filter(r => !r.story)) svg += rect(r, `fill="none" stroke="var(--muted)" stroke-opacity=".35" stroke-width="${0.75 * u}"`);
  for (const r of story) svg += rect(r, `fill="var(--card)"`) + rect(r, `fill="${fill(r)}"`);
  for (const r of story) svg += rect(r, `fill="none" stroke="var(--ink)" stroke-width="${1.25 * u}"`);
  for (const a of plan.areas || []) svg += rect(a, `fill="var(--muted)" fill-opacity=".08" stroke="var(--muted)" stroke-opacity=".35" stroke-width="${0.75 * u}"`);
  for (const d of plan.doors) {
    const gap = d.width ?? 2.2, t = 4 * u;
    const horizontal = d.side === "north" || d.side === "south";
    const inWing = room(d.a)?.story || room(d.b)?.story;
    svg += rect(horizontal ? { x: d.x - gap / 2, y: d.y - t / 2, w: gap, h: t } : { x: d.x - t / 2, y: d.y - gap / 2, w: t, h: gap },
      `fill="${inWing ? "var(--card)" : "var(--paper)"}"`);
  }
  const target = room(to);
  if (target) svg += rect(inset(target, -u), `fill="none" stroke="var(--rust)" stroke-width="${2.5 * u}"`);
  if (to && to !== from) {
    const s = from && room(from) ? [room(from).x + room(from).w / 2, room(from).y + room(from).h / 2] : [plan.entrance.x, plan.entrance.y];
    const g = [target.x + target.w / 2, target.y + target.h / 2];
    const pts = [s, ...route.doors, g].map(p => p.join(",")).join(" ");
    svg += `<polyline points="${pts}" fill="none" stroke="var(--rust)" stroke-width="${2.5 * u}" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="${5 * u} ${4 * u}"/>`;
    svg += `<circle cx="${s[0]}" cy="${s[1]}" r="${6 * u}" fill="var(--ink)" stroke="var(--card)" stroke-width="${2 * u}"/>`;
  }
  // Room labels: number, and the short name where it fits
  for (const r of plan.rooms) {
    if (r.x + 0.5 < b.x || r.x + 0.5 > b.x + b.w || r.y + 0.5 < b.y || r.y + 0.5 > b.y + b.h) continue;
    const isTarget = r.id === to;
    const color = isTarget ? "var(--rust)" : r.story ? "var(--ink)" : "var(--muted)";
    svg += `<text x="${r.x + 3 * u}" y="${r.y + 13 * u}" font-size="${11 * u}" font-weight="${r.story ? 600 : 400}" fill="${color}" font-family="var(--sans)">${r.id}</text>`;
    if (r.story && r.short && r.w / u > 34) {
      svg += `<text x="${r.x + 3 * u}" y="${r.y + 24 * u}" font-size="${9 * u}" fill="${isTarget ? "var(--rust)" : "var(--muted)"}" font-family="var(--sans)">${esc(r.short)}</text>`;
    }
  }
  const label = target ? `Floor plan. Go to room ${target.id}, ${target.name}.` : "Floor plan of the collection floor";
  return `<svg class="plan${big ? " big" : ""}" viewBox="${b.x} ${b.y} ${b.w} ${b.h}" role="img" aria-label="${esc(label)}">${svg}</svg>`;
}

// ---------------------------------------------------------------- events

function bind() {
  app.querySelectorAll("[data-do]").forEach(el => el.onclick = () => ({
    setup: () => { state.screen = "setup"; render(); },
    welcome: () => { reset(); render(); },
    begin: beginStory,
    leave, new: () => { reset(); render(); },
    retry: () => state.retry?.(),
    search: () => present(state.firstClue),
    found: foundIt,
    close: closeCase,
    skip: () => { state.unlocked = true; render(); document.getElementById("guess")?.scrollIntoView({ behavior: "smooth" }); },
    map: mapSheet,
    notes: notesSheet,
    whole: () => {
      const box = document.getElementById("closeup"), whole = box.classList.toggle("closeup") === false;
      document.getElementById("closeup-label").textContent = whole ? "The whole object" : "A close-up of it";
      el.textContent = whole ? "Show close-up" : "Show the whole object";
    },
  })[el.dataset.do]());

  app.querySelectorAll("[data-pick]").forEach(el => el.onclick = () => {
    state.prefs[el.dataset.pick] = el.dataset.value; render();
  });
  const input = document.getElementById("interest");
  if (input) {
    input.oninput = () => state.prefs.interest = input.value;
    input.onkeydown = e => { if (e.key === "Enter") beginStory(); };
  }
  app.querySelectorAll("[data-chip]").forEach(el => el.onclick = () => {
    state.prefs.interest = el.dataset.chip; input.value = el.dataset.chip;
  });
  app.querySelectorAll("[data-guess]").forEach(el => el.onclick = () => {
    state.guessed = Number(el.dataset.guess); state.unlocked = true; render();
    document.getElementById("guess")?.scrollIntoView({ behavior: "smooth" });
  });
  app.querySelectorAll("[data-lead]").forEach(el => el.onclick = () => follow(el.dataset.lead));
  app.querySelectorAll("[data-star]").forEach(el => el.onclick = () => { state.rating = Number(el.dataset.star); render(); });
  // A new screen or step starts at the top; a re-render of the same one (a guess, a star) keeps its place
  const key = state.screen + (state.step ? state.step.kind + (state.step.clue?.object.id || state.step.object?.id || "") : "");
  if (key !== lastKey) window.scrollTo(0, 0);
  lastKey = key;
}
let lastKey = "";

render();
