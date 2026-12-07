// The collection floor from above, as SVG: rooms with objects in ink, the rest of the floor in pencil,
// the way to the next room in rust. No DOM access, so it can be tested in Node.

import { html, raw } from "./util.js";   // raw: attribute strings built here from numbers and fixed colours only

/** The rooms on the shortest way from one room to another, and the doors between them. */
export function path(plan, start, goal) {
  const previous = new Map();
  const queue = [start];
  const seen = new Set([start]);
  while (queue.length) {
    const room = queue.shift();
    if (room === goal) break;
    for (const door of plan.doors) {
      if (door.a !== room && door.b !== room) continue;
      const next = door.a === room ? door.b : door.a;
      if (!seen.has(next)) {
        seen.add(next);
        previous.set(next, [room, door]);
        queue.push(next);
      }
    }
  }
  const rooms = [goal];
  const doors = [];
  let room = goal;
  while (previous.has(room)) {
    const [from, door] = previous.get(room);
    doors.unshift([door.x, door.y]);
    rooms.unshift(from);
    room = from;
  }
  return { rooms, doors };
}

export function union(rects) {
  return rects.reduce((u, r) => !u ? { x: r.x, y: r.y, w: r.w, h: r.h } : {
    x: Math.min(u.x, r.x),
    y: Math.min(u.y, r.y),
    w: Math.max(u.x + u.w, r.x + r.w) - Math.min(u.x, r.x),
    h: Math.max(u.y + u.h, r.y + r.h) - Math.min(u.y, r.y),
  }, null);
}

const grow = (r, d) => ({ x: r.x - d, y: r.y - d, w: r.w + 2 * d, h: r.h + 2 * d });
const middle = r => [r.x + r.w / 2, r.y + r.h / 2];

/**
 * The whole floor, kept simple: each room with its number, the rooms with objects in ink and the
 * rest in pencil. With `to`, that room is filled rust with its name, and a dashed line runs from
 * the visitor ("You") to it; in the same room, the "You" dot sits inside it.
 *
 * @param plan     the exhibition from the server (GET /exhibition)
 * @param from     the room the visitor is in, or null at the entrance
 * @param to       the room to go to, or null
 * @param visited  rooms the visitor found an object in
 * @param big      drawn large, in the floor plan sheet (room names shown where they fit)
 */
export function floorPlan(plan, { from = null, to = null, visited = new Set(), big = false }) {
  const room = id => plan.rooms.find(r => r.id === id);
  const story = plan.rooms.filter(r => r.story);
  const target = room(to);
  const route = target ? path(plan, from ?? plan.entrance.room, to) : null;
  const view = grow(union([...story, room(plan.entrance.room)]), 1);

  // Line widths and text sizes in screen pixels: u is plan units per pixel, for a phone-wide map.
  const u = view.w / (big ? 420 : 380);
  const rect = (r, attrs) => html`<rect x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" ${attrs}/>`;
  const fill = r => r.id === to ? "var(--rust-soft)" : visited.has(r.id) ? "var(--visited)" : "var(--card)";
  const pencil = `stroke="var(--muted)" stroke-opacity=".3" stroke-width="${0.75 * u}"`;
  const parts = [];

  for (const r of plan.rooms.filter(r => !r.story)) parts.push(rect(r, raw(`fill="none" ${pencil}`)));
  for (const r of story) parts.push(rect(r, raw(`fill="${fill(r)}"`)));
  for (const r of story) parts.push(rect(r, raw(`fill="none" stroke="var(--muted)" stroke-opacity=".7" stroke-width="${u}"`)));
  for (const a of plan.areas || []) parts.push(rect(a, raw(`fill="var(--muted)" fill-opacity=".08" ${pencil}`)));

  // Doors: gaps in the walls.
  for (const d of plan.doors) {
    const gap = d.width ?? 2.2;
    const t = 4 * u;
    const across = d.side === "north" || d.side === "south";
    const inWing = room(d.a)?.story || room(d.b)?.story;
    const r = across ? { x: d.x - gap / 2, y: d.y - t / 2, w: gap, h: t } : { x: d.x - t / 2, y: d.y - gap / 2, w: t, h: gap };
    parts.push(rect(r, raw(`fill="${inWing ? "var(--card)" : "var(--paper)"}"`)));
  }

  // Room numbers in the middle of each room; names where they fit, and always for the stop.
  for (const r of story) {
    const [cx, cy] = middle(r);
    const isTo = r.id === to;
    const named = isTo || (big && r.short && r.w / u > r.short.length * 5.6 + 8);   // ~5.6 px a letter
    parts.push(html`<text x="${cx}" y="${named ? cy - 2 * u : cy + 4.5 * u}" text-anchor="middle" font-size="${13 * u}"
      font-weight="600" fill="${isTo ? "var(--rust)" : "var(--ink)"}" fill-opacity="${isTo ? 1 : 0.75}">${r.id}</text>`);
    if (named && r.short) {
      parts.push(html`<text x="${cx}" y="${cy + 11 * u}" text-anchor="middle" font-size="${10 * u}"
        fill="${isTo ? "var(--rust)" : "var(--muted)"}">${r.short}</text>`);
    }
  }

  if (target) {
    parts.push(rect(grow(target, -u), raw(`fill="none" stroke="var(--rust)" stroke-width="${2.5 * u}"`)));
  }
  if (target || room(from)) {
    const here = room(from);
    const same = target && to === from;
    // The dot sits low in its room, clear of the room's number.
    const low = r => [middle(r)[0], r.y + r.h * 0.78];
    const start = same ? low(target) : here ? low(here) : [plan.entrance.x, plan.entrance.y];
    if (target && !same) {
      // The line ends just inside the stop's door, so it doesn't cross the stop's label.
      const door = route.doors.at(-1) ?? start;
      const [mx, my] = middle(target);
      const end = [door[0] + (mx - door[0]) * 0.3, door[1] + (my - door[1]) * 0.3];
      const points = [start, ...route.doors, end].map(p => p.join(",")).join(" ");
      parts.push(html`<polyline points="${points}" fill="none" stroke="var(--rust)" stroke-width="${2.5 * u}"
        stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="${5 * u} ${4 * u}"/>`);
    }
    parts.push(html`<circle cx="${start[0]}" cy="${start[1]}" r="${6 * u}" fill="var(--ink)" stroke="var(--card)" stroke-width="${2 * u}"/>`);
    parts.push(html`<text x="${start[0] + 9 * u}" y="${start[1] + 4 * u}" font-size="${11 * u}" font-weight="600"
      fill="var(--ink)" stroke="var(--card)" stroke-width="${3 * u}" paint-order="stroke">You</text>`);
  }

  const label = target ? `Floor plan. Go to room ${target.id}, ${target.name}.` : "Floor plan of the collection floor";
  return html`<svg class="plan${big ? " big" : ""}" viewBox="${view.x} ${view.y} ${view.w} ${view.h}" role="img" aria-label="${label}">${parts}</svg>`;
}
