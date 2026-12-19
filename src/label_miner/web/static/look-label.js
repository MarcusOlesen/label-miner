// Direction B, "Labelen": the label is the interface. What was read is set as a
// label of the same design as the one in the photo, next to it, and corrected
// there.

import { count, h, icon } from "./dom.js";
import { editableLabel, smallLabel } from "./label.js";
import {
  STATUS, button, checks, field, head, markedFields, offers, otherFields, progressBar, question, readButtons, rereading,
  result, reviewButtons, skippedNote, startNews, tallyLine,
} from "./parts.js";

const frame = (className) => (places) => h("div.window", { class: className }, Object.values(places));

export function start(context) {
  const { actions, state } = context;
  return {
    frame: frame("start"),
    regions: {
      head: () => head(context, "Label Miner"),
      body: () => h("div.start-page", {},
        h("div.drop.paper", {},
          h("p.eyebrow", {}, "Outlet · billeder af labels"),
          h("h2", {}, "Træk billeder hertil"),
          h("p", {}, "Billeder, ZIP-filer eller en mappe"),
          h("hr"),
          h("div.row", {},
            button("Vælg billeder…", () => actions.choose(), { kind: "primary", key: "choose", disabled: state.opening }),
            button("Vælg mappe…", () => actions.choose(true), { kind: "quiet", key: "choose-folder", disabled: state.opening }))),
        startNews(context)),
    },
  };
}

export function read(context) {
  const { actions, state } = context;
  const { batch, photos } = state;
  return {
    frame: frame("read"),
    regions: {
      head: () => head(context, batch.name, count(batch.total, "billede", "billeder"), readButtons(context)),
      progress: () => h("section.progress", {}, batch.reading && progressBar(batch),
        h("p", {}, h("b", {}, batch.step.title), h("span", {}, batch.step.detail)), tallyLine(state)),
      body: () => h("div.shelf", { "data-scroll": "shelf" }, photos.map((photo) => onTheShelf(photo, actions))),
    },
  };
}

function onTheShelf(photo, actions) {
  if (photo.status === "reading" || !photo.layout) return h("div.slot", {}, photo.reading ? "Læser igen…" : "Venter");
  const { word, icon: name } = STATUS[photo.status];
  const { mk_varenummer, varenavn, price } = photo.fields;
  return h("button.mini.paper", {
    type: "button", key: `photo-${photo.id}`, class: photo.status, onclick: () => actions.open(photo.id),
    "aria-label": [word, mk_varenummer, varenavn, photo.question].filter(Boolean).join(", "),
  },
    smallLabel(photo.layout, photo.fields),
    h("span.mini-foot", {}, h("span.tag", {}, icon(name, 16), word), h("span", {}, photo.status === "approved" ? price : photo.question)));
}

export function review(context) {
  const { actions, state, photo } = context;
  const { batch, label } = state;
  const reading = state.photos[label.id]?.status === "reading";
  return {
    frame: (place) => h("div.window.review", {},
      place.head, place.queue,
      h("div.review-page", {}, place.photo,
        h("div.review-main", {},
          h("div.review-scroll", {}, place.question, h("div.work", {}, place.label, place.offers)),
          place.checks, place.footer))),
    regions: {
      head: () => head(context, batch.name, label.file, button("Alle labels", () => actions.overview(), { kind: "quiet", key: "overview" })),
      queue: () => queueStrip(context),
      photo: () => photo,
      question: () => !reading && question(context),
      label: () => reading ? rereading(label) : [
        h("div.paper.the-label", { role: "group", "aria-label": "Labelen, som den er læst" },
          editableLabel(label.layout, {
            fields: state.fields, marked: markedFields(state), locked: state.working === "search", onInput: actions.type,
          })),
        h("div.beside", {}, otherFields(state).map((key) => field(key, context)), field("price", context)),
      ],
      offers: () => !reading && offers(context),
      checks: () => checks(context),
      footer: () => h("footer.foot", {}, h("span.spacer"), !reading && reviewButtons(context)),
    },
  };
}

function queueStrip({ state, actions }) {
  const { queue, photos, label } = state;
  if (!queue.length) return [];
  const left = queue.filter((id) => ["review", "reading"].includes(photos[id].status)).length;
  return h("nav.queue", { "aria-label": "Labels, der skal gennemses" },
    h("div.queue-numbers", { "data-scroll": "queue" }, queue.map((id, index) => {
      const { status, fields } = photos[id];
      const word = STATUS[status].word.toLowerCase();
      return h("button", {
        type: "button", key: `queue-${id}`, class: status, "aria-current": id === label.id ? "true" : null, disabled: status === "reading",
        title: [fields?.mk_varenummer, fields?.varenavn, `– ${word}`].filter(Boolean).join(" "),
        "aria-label": `Label ${index + 1}, ${word}`, onclick: () => actions.open(id),
      }, status === "approved" ? icon("check", 16) : status === "skipped" ? icon("skip", 16) : String(index + 1));
    })),
    h("span.sub", {}, left ? `${left} tilbage` : "Alle er gennemset"));
}

export function done(context) {
  const { actions, state } = context;
  const { batch } = state;
  return {
    frame: frame("done"),
    regions: {
      head: () => head(context, batch.name, `${count(batch.total, "billede", "billeder")} · ${count(batch.sheet.rows.length, "vare", "varer")}`,
        button("Alle labels", () => actions.shelf(), { kind: "quiet", key: "shelf" }),
        button("Læs flere billeder…", () => actions.choose(), { key: "again" })),
      result: () => [result(context), skippedNote(context)],
      body: () => sheet(context),
    },
  };
}

const LETTERS = "ABCDEFGHIJKL";
const NUMBERS = new Set([2, 3]); // the columns with item and order numbers

// The rows as they are in the file, batch name and column names included
function sheet({ state, actions }) {
  const { columns, title, rows } = state.batch.sheet;
  const cell = (row, index) => (value, column) =>
    h("td", { class: `${NUMBERS.has(column) ? "mono" : ""} ${typeof value === "number" ? "number" : ""}` },
      column === 1 ? h("button.row-button", { type: "button", key: `row-${index}`, title: "Ret labelen" }, String(value || "Uden navn"))
        : [column === 7 && row.skipped && icon("warn", 16), String(value)]);
  return h("div.sheet", { "data-scroll": "sheet" }, h("table", {},
    h("thead", { "aria-hidden": "true" }, h("tr", {}, h("th"), columns.map((_, index) => h("th", {}, LETTERS[index])))),
    h("tbody", {},
      h("tr", {}, h("th", {}, "1"), h("td", { colspan: String(columns.length) }, h("b", {}, title))),
      h("tr.names", {}, h("th", {}, "2"), columns.map((name) => h("td", {}, name))),
      rows.map((row, index) => h("tr.item", { class: row.skipped ? "skipped" : "", onclick: () => actions.open(row.photos[0]) },
        h("th", {}, String(index + 3)), row.cells.map(cell(row, index)))))));
}
