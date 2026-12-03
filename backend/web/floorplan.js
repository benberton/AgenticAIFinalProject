// The collection floor from above, as SVG. Same drawing as FloorPlanView in the iPhone app
// (StoryAgent/Exhibition.swift): rooms with objects in ink, the rest of the floor in pencil,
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
 * @param plan     the exhibition from the server (GET /exhibition)
 * @param from     the room the visitor is in, or null at the entrance
 * @param to       the room to go to, or null
 * @param visited  rooms the visitor found an object in
 * @param frame    "route" (just the way there) or "wing" (all rooms with objects)
 * @param big      drawn large, in the floor plan sheet
 */
export function floorPlan(plan, { from = null, to = null, visited = new Set(), frame = "wing", big = false }) {
  const room = id => plan.rooms.find(r => r.id === id);
  const story = plan.rooms.filter(r => r.story);
  const target = room(to);
  const route = target ? path(plan, from ?? plan.entrance.room, to) : null;

  let view = grow(union([...story, room(plan.entrance.room)]), 1);
  if (frame === "route" && route) {
    const r = union(route.rooms.map(room).filter(Boolean));
    if (r) view = grow(r, route.rooms.length === 1 ? 4 : 1.5);
  }

  // Line widths and text sizes are given in screen pixels: u is plan units per pixel.
  const u = view.w / (big ? 640 : 560);
  const rect = (r, attrs) => html`<rect x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" ${attrs}/>`;
  const fill = r => r.id === to ? "var(--rust-soft)" : visited.has(r.id) ? "var(--visited)" : "var(--card)";
  const pencil = `stroke="var(--muted)" stroke-opacity=".35" stroke-width="${0.75 * u}"`;
  const parts = [];

  for (const r of plan.rooms.filter(r => !r.story)) parts.push(rect(r, raw(`fill="none" ${pencil}`)));
  for (const r of story) parts.push(rect(r, raw(`fill="var(--card)"`)), rect(r, raw(`fill="${fill(r)}"`)));
  for (const r of story) parts.push(rect(r, raw(`fill="none" stroke="var(--ink)" stroke-width="${1.25 * u}"`)));
  for (const a of plan.areas || []) parts.push(rect(a, raw(`fill="var(--muted)" fill-opacity=".08" ${pencil}`)));

  // Doors: gaps in the walls. Wide gaps join rooms that share one hall.
  for (const d of plan.doors) {
    const gap = d.width ?? 2.2;
    const t = 4 * u;
    const across = d.side === "north" || d.side === "south";
    const inWing = room(d.a)?.story || room(d.b)?.story;
    const r = across ? { x: d.x - gap / 2, y: d.y - t / 2, w: gap, h: t } : { x: d.x - t / 2, y: d.y - gap / 2, w: t, h: gap };
    parts.push(rect(r, raw(`fill="${inWing ? "var(--card)" : "var(--paper)"}"`)));
  }

  if (target) {
    parts.push(rect(grow(target, -u), raw(`fill="none" stroke="var(--rust)" stroke-width="${2.5 * u}"`)));
  }
  if (target && to !== from) {
    const start = room(from) ? middle(room(from)) : [plan.entrance.x, plan.entrance.y];
    const points = [start, ...route.doors, middle(target)].map(p => p.join(",")).join(" ");
    parts.push(html`<polyline points="${points}" fill="none" stroke="var(--rust)" stroke-width="${2.5 * u}"
      stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="${5 * u} ${4 * u}"/>`);
    parts.push(html`<circle cx="${start[0]}" cy="${start[1]}" r="${6 * u}" fill="var(--ink)" stroke="var(--card)" stroke-width="${2 * u}"/>`);
  }

  // Room labels: the number, and the short name where it fits
  const inView = r => r.x + 0.5 >= view.x && r.x + 0.5 <= view.x + view.w && r.y + 0.5 >= view.y && r.y + 0.5 <= view.y + view.h;
  for (const r of plan.rooms.filter(inView)) {
    const color = r.id === to ? "var(--rust)" : r.story ? "var(--ink)" : "var(--muted)";
    parts.push(html`<text x="${r.x + 3 * u}" y="${r.y + 13 * u}" font-size="${11 * u}" font-weight="${r.story ? 600 : 400}" fill="${color}">${r.id}</text>`);
    if (r.story && r.short && r.w / u > 34) {
      parts.push(html`<text x="${r.x + 3 * u}" y="${r.y + 24 * u}" font-size="${9 * u}" fill="${r.id === to ? "var(--rust)" : "var(--muted)"}">${r.short}</text>`);
    }
  }

  const label = target ? `Floor plan. Go to room ${target.id}, ${target.name}.` : "Floor plan of the collection floor";
  return html`<svg class="plan${big ? " big" : ""}" viewBox="${view.x} ${view.y} ${view.w} ${view.h}" role="img" aria-label="${label}">${parts}</svg>`;
}
