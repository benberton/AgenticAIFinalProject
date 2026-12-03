// Small helpers with no DOM access, so they can be tested in Node (see test.mjs).

/** Markup that is already safe, e.g. the result of `html`. */
export class Raw {
  constructor(text) { this.text = text; }
  toString() { return this.text; }
}

/** Marks a trusted string (written in this code, never from the server) as markup. */
export const raw = text => new Raw(text);

/** Escapes text for HTML content and attribute values. */
export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function toMarkup(value) {
  if (value == null || value === false) return "";
  if (value instanceof Raw) return value.text;
  if (Array.isArray(value)) return value.map(toMarkup).join("");
  return esc(value);
}

/** Template tag for markup: every value is escaped unless it is already markup (Raw).
 *  Arrays are joined, null and false render nothing. */
export function html(strings, ...values) {
  let out = strings[0];
  values.forEach((value, i) => { out += toMarkup(value) + strings[i + 1]; });
  return new Raw(out);
}

/** A link or image address from the server: only http(s), anything else becomes "#". */
export function safeUrl(url) {
  try {
    const u = new URL(url, "http://localhost/");
    return u.protocol === "http:" || u.protocol === "https:" ? url : "#";
  } catch {
    return "#";
  }
}

/** A museum photo, loaded through the story server (GET /image): the Africa archive refuses
 *  browsers. Anything that isn't a web address becomes "#". */
export function imageUrl(url) {
  const safe = safeUrl(url);
  return safe === "#" ? safe : `/image?url=${encodeURIComponent(safe)}`;
}

export const noDot = text => (text || "").replace(/\.$/, "");

/** "1975 (1975–1975)" -> "1975": drop a range that only repeats the date. */
export function tidyDate(date) {
  const m = /^(.*?)\s*\((.+)–(.+)\)$/.exec(date || "");
  return m && m[2] === m[3] && m[1] === m[2] ? m[1] : (date || "");
}
