// Direction A, "Hjemme": the computer's own look. The labels in a list at the
// side, the photo in the middle, the question, the products and the fields to
// the right.

import { count, h, icon } from "./dom.js";
import { fieldsOf } from "./label.js";
import {
  STATUS, button, checks, field, head, isDone, offers, otherFields, progressBar, question, readButtons, rereading, result,
  reviewButtons, skippedNote, startNews, tallyLine,
} from "./parts.js";

const frame = (className) => (places) => h("div.window", { class: className }, Object.values(places));

export function start(context) {
  const { actions, state } = context;
  return {
    frame: frame("start"),
    regions: {
      head: () => head(context, "Label Miner"),
      body: () => h("div.start-page", {},
        h("div.drop", {}, icon("photos", 48), h("h2", {}, "Træk billeder hertil"), h("p", {}, "Billeder, ZIP-filer eller en mappe"),
          h("div.row", {},
            button("Vælg billeder…", () => actions.choose(), { kind: "primary big", key: "choose", disabled: state.opening }),
            button("Vælg mappe…", () => actions.choose(true), { kind: "big", key: "choose-folder", disabled: state.opening }))),
        startNews(context)),
    },
  };
}

export function read(context) {
  const { state } = context;
  const { batch, photos } = state;
  return {
    frame: frame("read"),
    regions: {
      head: () => head(context, batch.name, count(batch.total, "billede", "billeder"), readButtons(context)),
      progress: () => h("section.progress", {},
        h("p", {}, h("b", {}, batch.step.title), h("span.spacer"), h("span", {}, batch.step.detail)),
        batch.reading && progressBar(batch), tallyLine(state, true)),
      body: () => h("div.grid", { "data-scroll": "grid" }, photos.map((photo) => thumbnail(photo, context))),
    },
  };
}

function thumbnail(photo, { actions, photoAddress }) {
  const { word, icon: name } = STATUS[photo.status];
  const known = photo.status !== "reading";
  return h("button.thumb", { type: "button", key: `photo-${photo.id}`, class: photo.status, disabled: !known, onclick: () => actions.open(photo.id) },
    h("span.thumb-image", {}, known && h("img", { src: photoAddress(photo, "&small=1"), alt: "", loading: "lazy" }),
      name && h("span.badge", {}, icon(name, 16))),
    h("b", {}, photo.fields?.mk_varenummer || photo.file),
    h("small", {}, known ? photo.question || word : photo.reading ? "Læser igen…" : "Venter"));
}

export function review(context) {
  const { actions, state, photo } = context;
  const { batch, label } = state;
  const reading = state.photos[label.id]?.status === "reading";
  // Antal is only a field to check when it counts; the photo shows it anyway
  const onLabel = fieldsOf(label.layout).filter((key) => key !== "antal" || label.antal_counts);
  const keys = [...onLabel, ...otherFields(state), "price"];
  const form = () => h("section", {}, h("h3", {}, "Labelen"), h("div.form", {}, keys.map((key) => field(key, context))));
  // The fields come first when they are what the label is opened for: it is
  // finished already, or something on it must be typed
  const typing = isDone(label) || (!label.candidates.length && label.question?.fields.length > 0);
  const parts = () => (typing ? [form(), h("section", {}, offers(context))] : [h("section", {}, offers(context)), form()]);
  return {
    frame: (place) => h("div.window.review", {}, place.head,
      h("div.review-page", {}, place.queue, place.photo, h("div.detail", {}, place.main, place.checks, place.footer))),
    regions: {
      head: () => head(context, batch.name, label.file, button("Alle labels", () => actions.overview(), { key: "overview" })),
      queue: () => sidebar(context),
      photo: () => photo,
      main: () => h("div.detail-scroll", { "data-scroll": `detail-${label.id}` }, reading ? rereading(label) : [question(context), parts()]),
      checks: () => checks(context),
      footer: () => {
        const at = state.queue.indexOf(label.id);
        return h("footer.foot", {}, at >= 0 && h("span.sub", {}, `${at + 1} af ${state.queue.length}`), h("span.spacer"), !reading && reviewButtons(context));
      },
    },
  };
}

function sidebar(context) {
  const { photos, queue } = context.state;
  const waiting = queue.filter((id) => photos[id].status === "review" || (photos[id].status === "reading" && photos[id].reading));
  const having = (status) => photos.filter((photo) => photo.status === status).map((photo) => photo.id);
  const part = (title, ids) => ids.length > 0 && [
    h("h3", {}, `${title} · ${ids.length}`),
    h("ul", {}, ids.map((id) => h("li", {}, row(photos[id], context)))),
  ];
  return h("nav.side.queue", { "aria-label": "Labels", "data-scroll": "side" },
    part("Skal gennemses", waiting), part("Sprunget over", having("skipped")), part("Klar", having("approved")));
}

function row(photo, { state, actions, photoAddress }) {
  const { fields, status, question: asked } = photo;
  return h("button.side-row", {
    type: "button", key: `side-${photo.id}`, "aria-current": photo.id === state.label.id ? "true" : null,
    disabled: status === "reading", onclick: () => actions.open(photo.id),
  },
    h("img", { src: photoAddress(photo, "&small=1"), alt: "", loading: "lazy" }),
    h("b", {}, fields?.varenavn || photo.file),
    h("small", {}, status === "reading" ? "Læser igen…" : asked || [fields.mk_varenummer, fields.price].filter(Boolean).join(" · ")));
}

export function done(context) {
  const { actions, state } = context;
  const { batch } = state;
  return {
    frame: frame("done"),
    regions: {
      head: () => head(context, batch.name, count(batch.total, "billede", "billeder"),
        button("Alle labels", () => actions.shelf(), { key: "shelf" }),
        button("Læs flere billeder…", () => actions.choose(), { key: "again" })),
      result: () => [result(context), skippedNote(context)],
      body: () => [table(context), h("p.hint", {}, `${count(batch.sheet.rows.length, "række", "rækker")} fra ${count(batch.total, "billede", "billeder")} · Klik på en række for at rette den.`)],
    },
  };
}

// The columns of the file that say something about the item, by their place in it
const COLUMNS = [[1, "Varenavn"], [2, "Varenummer"], [3, "Ordrenummer"], [4, "Stand"], [5, "STK"], [7, "Pris / kommentar"]];

function table({ state, actions }) {
  const cell = (item, number) => ([index]) =>
    h("td", { class: index === 5 ? "number" : "" },
      index === 1 ? h("button.row-button", { type: "button", key: `row-${number}`, title: "Ret labelen" }, String(item.cells[1] || "Uden navn"))
        : [index === 7 && item.skipped && icon("warn", 16), String(item.cells[index])]);
  return h("div.table", { "data-scroll": "table" }, h("table", {},
    h("thead", {}, h("tr", {}, COLUMNS.map(([index, name]) => h("th", { class: index === 5 ? "number" : "" }, name)))),
    h("tbody", {}, state.batch.sheet.rows.map((item, number) =>
      h("tr.item", { class: item.skipped ? "skipped" : "", onclick: () => actions.open(item.photos[0]) }, COLUMNS.map(cell(item, number)))))));
}
