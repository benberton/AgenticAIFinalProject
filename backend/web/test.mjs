// Tests for the parts of the web app that need no browser. Run in this folder:
//   node --test

import assert from "node:assert/strict";
import test from "node:test";

import { floorPlan, path, union } from "./floorplan.js";
import { esc, html, imageUrl, raw, safeUrl, tidyDate } from "./util.js";

test("html escapes values from the server", () => {
  const name = '<img src=x onerror="alert(1)">';
  assert.equal(String(html`<p>${name}</p>`), "<p>&lt;img src=x onerror=&quot;alert(1)&quot;&gt;</p>");
  assert.equal(String(html`<a title="${`" onclick="x`}">`), '<a title="&quot; onclick=&quot;x">');
});

test("html keeps markup, joins arrays and drops null and false", () => {
  const items = ["a", "<b>"].map(x => html`<li>${x}</li>`);
  assert.equal(String(html`<ul>${items}</ul>${null}${false}${raw("<hr>")}`), "<ul><li>a</li><li>&lt;b&gt;</li></ul><hr>");
  assert.equal(String(html`${0}`), "0");
});

test("esc handles empty values", () => {
  assert.equal(esc(undefined), "");
  assert.equal(esc(null), "");
});

test("safeUrl allows only web links", () => {
  assert.equal(safeUrl("https://rietberg.ch/sammlungen/2018-45"), "https://rietberg.ch/sammlungen/2018-45");
  assert.equal(safeUrl("javascript:alert(1)"), "#");
  assert.equal(safeUrl("data:text/html,x"), "#");
});

test("tidyDate drops a range that only repeats the date", () => {
  assert.equal(tidyDate("1975 (1975–1975)"), "1975");
  assert.equal(tidyDate("Edo period (1700–1800)"), "Edo period (1700–1800)");
  assert.equal(tidyDate(""), "");
});

// A small floor: 1 - 2 - 3, and 4 off room 2
const plan = {
  entrance: { room: 1, x: 1, y: 1 },
  rooms: [
    { id: 1, x: 0, y: 0, w: 10, h: 10, story: true, short: "One", name: "One" },
    { id: 2, x: 10, y: 0, w: 10, h: 10, story: true, short: "Two", name: "Two" },
    { id: 3, x: 20, y: 0, w: 10, h: 10, story: true, short: "Three", name: "Three <&>" },
    { id: 4, x: 10, y: 10, w: 10, h: 10, story: false, name: "Four" },
  ],
  doors: [
    { a: 1, b: 2, x: 10, y: 5, side: "east" },
    { a: 2, b: 3, x: 20, y: 5, side: "east" },
    { a: 2, b: 4, x: 15, y: 10, side: "south" },
  ],
};

test("path finds the rooms and doors on the shortest way", () => {
  assert.deepEqual(path(plan, 1, 3), { rooms: [1, 2, 3], doors: [[10, 5], [20, 5]] });
  assert.deepEqual(path(plan, 2, 2), { rooms: [2], doors: [] });
});

test("union covers all rectangles", () => {
  assert.deepEqual(union(plan.rooms), { x: 0, y: 0, w: 30, h: 20 });
});

test("floorPlan draws the route and escapes room names", () => {
  const svg = String(floorPlan(plan, { from: 1, to: 3 }));
  // From low in the visitor's room, through the doors, to just inside the stop's door
  assert.match(svg, /<polyline points="5,7.8\d* 10,5 20,5 21.5,5"/);
  assert.match(svg, /aria-label="Floor plan. Go to room 3, Three &lt;&amp;&gt;."/);
  assert.doesNotMatch(svg, /<&>/);
});

test("imageUrl sends museum photos through the server", () => {
  assert.equal(imageUrl("https://africa-art-archive.ch/a b.jpg"), "/image?url=https%3A%2F%2Fafrica-art-archive.ch%2Fa%20b.jpg");
  assert.equal(imageUrl("javascript:alert(1)"), "#");
});
