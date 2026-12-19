// A label set like the one in the photo. Each label design says how its label
// looks (Layout in designs.py), so a design that is added there is shown here
// without any code of its own.

import { h, icon } from "./dom.js";

export const FIELD_NAMES = {
  mk_varenummer: "Varenummer",
  varenavn: "Varenavn",
  mk_ordrenr: "Ordrenummer",
  stand: "Stand",
  antal: "Antal",
  price: "Pris / kommentar",
};

export function fieldsOf(layout) {
  return layout.lines.flatMap(([kind, what]) =>
    kind === "field" ? [what] : kind === "box" ? fieldsOf({ lines: what }) : kind === "ends" ? what.map(([, key]) => key) : []);
}

// The label as it was read, to look at
export function smallLabel(layout, fields) {
  const value = (key) => fields[key] || h("span.unread", {}, "ikke læst");
  return draw(layout, "small", (key, size) => h("div.line", { class: size }, value(key)), value);
}

// The label to correct. edit: {fields, marked: [key], locked, onInput(key, value)}
export function editableLabel(layout, edit) {
  const marked = (key) => edit.marked.includes(key);
  const input = (key, size) => h("div.line.field", { class: `${size} ${marked(key) ? "marked" : ""}` },
    labelInput(key, edit, { long: key === "varenavn" }), marked(key) && icon("warn", 16));
  return draw(layout, "editable", input, (key) =>
    h("span.field", { class: marked(key) ? "marked" : "" }, labelInput(key, edit, {}), marked(key) && icon("warn", 16)));
}

function draw(layout, className, field, inline) {
  const line = ([kind, what, size]) => ({
    print: () => h("div.print", {}, what),
    field: () => field(what, size),
    box: () => h("div.box", {}, what.map(line)),
    rule: () => h("hr"),
    ends: () => h("div.ends", {}, what.map(([word, key]) => h("label", {}, h("span", {}, word), " ", inline(key)))),
  })[kind]?.();
  return h("div.paper-label", { class: `${className} ${layout.align}` }, layout.lines.map(line));
}

// One field, however it is drawn: typing goes to onInput, and Enter is left to
// the window ("Godkend") instead of making a new line
export function labelInput(key, { fields, marked, locked, onInput }, { long = false, id } = {}) {
  const props = {
    key: `field-${key}`, id, "aria-label": id ? null : FIELD_NAMES[key], "aria-invalid": marked.includes(key) ? "true" : null,
    spellcheck: "false", autocomplete: "off", value: fields[key] ?? "", "data-field": key, readonly: locked,
    oninput: (event) => {
      if (long) fit(event.target);
      onInput(key, event.target.value);
    },
  };
  if (!long) return h("input", { type: "text", inputmode: key === "antal" ? "numeric" : null, ...props });
  const area = h("textarea", { rows: 1, ...props });
  new ResizeObserver(() => fit(area)).observe(area);
  return area;
}

function fit(area) {
  area.style.height = "auto";
  area.style.height = `${area.scrollHeight}px`;
}
