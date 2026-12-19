// What both looks have: the same words and the same behaviour, drawn by each
// look's own style sheet.

import { count, h, icon } from "./dom.js";
import { FIELD_NAMES, fieldsOf, labelInput } from "./label.js";

export const STATUS = {
  reading: { word: "Læser…", icon: null },
  review: { word: "Gennemse", icon: "warn" },
  approved: { word: "Klar", icon: "check" },
  skipped: { word: "Sprunget over", icon: "skip" },
};

export const button = (label, onclick, { kind = "", name, key = label, ...props } = {}) =>
  h("button.button", { type: "button", class: kind, onclick, key, ...props }, name && icon(name, 18), label);

export const head = ({ actions, state }, title, sub, ...more) =>
  h("header.head", {}, h("h1", {}, title), sub && h("span.sub", {}, sub), h("span.spacer"), more,
    h("button.button.only-icon", {
      type: "button", key: "settings", title: `Indstillinger (${state.mac ? "⌘" : "Ctrl+"},)`, "aria-label": "Indstillinger",
      onclick: () => actions.settings(),
    }, icon("gear")));

export const tally = ({ photos, batch }) => {
  const having = (status) => photos.filter((photo) => photo?.status === status).length;
  return { ready: having("approved"), review: having("review"), left: batch.total - batch.read };
};

export const progressBar = ({ read, total }) =>
  h("div.bar", {
    role: "progressbar", "aria-label": "Billeder læst", "aria-valuemin": "0", "aria-valuemax": String(total), "aria-valuenow": String(read),
  }, h("i", { style: { width: `${(100 * read) / total}%` } }));

export const tallyLine = (state, showLeft = false) => {
  const { ready, review, left } = tally(state);
  return h("p.tally", {}, h("span.ok", {}, icon("checkCircle", 18), `${ready} klar`),
    review > 0 && h("span.warn", {}, icon("warn", 18), review === 1 ? "1 skal gennemses" : `${review} skal gennemses`),
    showLeft && left > 0 && h("span", {}, `${left} venter`));
};

// The buttons over the labels while they are read, or looked at afterwards
export function readButtons({ state, actions }) {
  const { review } = tally(state);
  return [
    state.batch.settled ? button("Vis resultatet", () => actions.shelf(), { kind: "primary", key: "shelf" })
      : button("Læs andre billeder…", () => actions.choose(), { kind: "quiet", key: "again" }),
    review > 0 && button(`Gennemse labels (${review})`, () => actions.review(), { kind: "primary", key: "review" }),
  ];
}

// ---- The label in review ---------------------------------------------------------

export const markedFields = ({ label }) => label.question?.fields ?? [];

// The fields that count but have no place on this design's label
export const otherFields = ({ label }) =>
  label.antal_counts && !fieldsOf(label.layout).includes("antal") ? ["antal"] : [];

export const field = (key, { state, actions }) => {
  const marked = markedFields(state);
  const id = `field-${key}`;
  return h("div.form-field", { class: `${key} ${marked.includes(key) ? "marked" : ""}` },
    h("label", { for: id }, marked.includes(key) && icon("warn", 14), FIELD_NAMES[key]),
    labelInput(key, { fields: state.fields, marked, locked: state.working === "search", onInput: actions.type }, { id }));
};

export const isDone = (label) => label.status === "approved";

export function question({ state }) {
  const { label } = state;
  const asked = label.question;
  const fine = isDone(label)
    ? ["Ret labelen", label.by_user ? "Du har godkendt den. Ret det, der er forkert, og godkend igen."
      : "Den blev godkendt automatisk. Ret det, der er forkert, og godkend igen."]
    : ["Varen er fundet", "Godkend, hvis den passer til labelen på billedet."];
  const [title, detail] = asked ? [asked.title, asked.detail] : fine;
  return h("section.question", { tabindex: "-1", "data-question": true, class: asked?.severity ?? "fine" },
    asked && icon("warn", 22),
    h("div", {}, h("h2", {}, title), detail.split("\n").map((line) => h("p", {}, line)),
      asked?.others.length > 0 && h("p.others", {}, asked.others.join(" · "))));
}

// The webshop's products. Picking one only fills in the fields
export function offers({ state, actions, search }) {
  const { label, working } = state;
  const { candidates, answer } = label;
  const searching = working === "search";
  return [
    h("h3", {}, candidates.length ? "Hvilken vare er det?" : "Find varen på hjemmesiden"),
    searchBar({ actions, search, searching }),
    h("div.offers-tools", {},
      h("button.website", { type: "button", key: "website", onclick: () => actions.openWebsite() }, icon("link", 16), h("span")),
      candidates.length > 0 && h("span.hint", {}, candidates.length === 1 ? "Tryk 1" : `Tryk 1–${Math.min(9, candidates.length)}`)),
    answer && !searching && h("p.answer", { class: answer.ok ? "ok" : "" }, answer.message),
    h("div.offers", { role: "radiogroup", "aria-label": "Varer på hjemmesiden", "aria-busy": String(searching) },
      candidates.map((product, index) => offer(product, index, label, actions))),
  ];
}

// It says what the label's fields do, until the user types something else in it
function searchBar({ actions, search, searching }) {
  const form = h("form.search", { role: "search", onsubmit: (event) => { event.preventDefault(); actions.search(); } },
    icon("search", 18),
    h("input", {
      type: "search", "data-search": true, key: "search", "aria-label": "Søg på hjemmesiden efter nummer eller navn",
      placeholder: "Nummer eller navn", value: search().text, spellcheck: "false", autocomplete: "off",
      oninput: (event) => actions.typeSearch(event.target.value),
    }),
    h("button.search-label", {
      type: "button", key: "search-label", title: "Brug labelens nummer og navn igen", "aria-label": "Brug labelens nummer og navn igen",
      onclick: (event) => { event.target.closest("form").querySelector("input").focus(); actions.typeSearch(null); },
    }, icon("undo", 16)),
    h("button.button.small", { type: "submit", key: "search-button", disabled: searching }, searching ? "Søger…" : "Søg"));
  return form;
}

// While the user types, only what changes is drawn: the field typed in stays
export function showSearch(place, { text, own, changed, url }) {
  const input = place.querySelector("[data-search]");
  if (!input) return;
  if (input.value !== text) input.value = text;
  place.querySelector(".search-label").hidden = !own;
  place.querySelector(".search .button").classList.toggle("primary", changed);
  place.querySelector(".website span").textContent = url ? "Åbn varen i browseren" : "Søg i browseren";
}

function offer(product, index, label, actions) {
  const picked = label.selected === index;
  const how = product.chosen_before ? `valgt før (${count(product.chosen_before, "gang", "gange")})`
    : product.found_by && `fundet via ${product.found_by}`;
  const price = label.part ? "delvis vare – ingen pris" : product.shown_price || "ingen pris";
  const pick = () => actions.pick(index);
  const onkeydown = (event) => {
    if (event.target !== event.currentTarget || ![" ", "Enter"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    if (!event.repeat) pick();
  };
  return h("div.offer-row", {},
    h("div.offer", { role: "radio", tabindex: "0", "aria-checked": String(picked), key: `offer-${product.id ?? index}`, onclick: pick, onkeydown },
      h("kbd", { "aria-hidden": "true" }, index < 9 ? String(index + 1) : ""),
      h("span.offer-image", {}, product.image && h("img", { src: smallPicture(product.image), alt: "", loading: "lazy" })),
      h("span.offer-text", {}, h("b", {}, product.name),
        h("small", {}, [price, product.sku, how].filter(Boolean).join(" · "))),
      h("span.offer-tick", {}, picked && icon("check"))),
    h("button.offer-link", {
      type: "button", key: `link-${product.id ?? index}`, title: "Åbn varen på hjemmesiden",
      "aria-label": `Åbn ${product.name} på hjemmesiden`, onclick: () => actions.openProduct(product.url),
    }, icon("link", 16)));
}

// The webshop makes any size of its pictures
const smallPicture = (address) => `${address}${address.includes("?") ? "&" : "?"}width=160`;

// Why "Godkend" didn't approve it. Enter never answers this
export function checks({ state, actions }) {
  if (!state.checks.length) return [];
  const blocked = state.checks.some((check) => check.blocking);
  return h("div.checks", { role: "alert" }, icon("warn"),
    h("div", {}, state.checks.map((check) => h("p", {}, h("b", {}, `${check.title}.`), " ", check.detail))),
    !blocked && button("Godkend alligevel", () => actions.approve(state.checks.map((check) => check.code)), { kind: "small" }));
}

export function reviewButtons({ state, actions }) {
  const done = isDone(state.label);
  const disabled = state.working === "search";
  return [
    button(done ? "Annuller" : "Spring over", () => actions.skip(), { kind: "quiet", key: "skip", disabled }),
    h("button.button.approve", { type: "button", key: "approve", disabled, onclick: () => actions.approve() },
      icon("check"), done ? "Godkend rettelsen" : "Godkend", h("kbd", { "aria-hidden": "true" }, "⏎")),
  ];
}

export const rereading = (label) =>
  h("div.rereading", { role: "status" }, h("i.spinner"), h("p", {}, "Læser billedet igen…"), h("small", {}, label.file));

// ---- The result --------------------------------------------------------------------

export function result({ state, actions }) {
  const { batch, copied } = state;
  const failed = batch.step.tone === "error";
  const copy = button(copied ? "Kopieret" : "Kopiér resultat", () => actions.copy(),
    { name: copied ? "check" : "copy", key: "copy", kind: batch.saved || failed ? "" : "primary" });
  const saving = !batch.step.actions.length;
  const buttons = saving ? [] : failed ? [copy, button("Gem igen", () => actions.save(), { kind: "primary", key: "save" })]
    : !batch.saved ? [button("Gem som Excel-fil", () => actions.save(), { key: "save" }), copy]
      : [button("Vis i mappe", () => actions.showExcel(), { name: "folder", kind: "quiet", key: "show" }), copy,
        button("Åbn Excel-filen", () => actions.openExcel(), { kind: "primary", key: "open" })];
  return h("section.result", { class: batch.step.tone },
    h("span.mark", {}, saving ? h("i.spinner") : icon(failed ? "warn" : "checkCircle", 28)),
    h("div", {}, h("h2", {}, batch.step.title), h("p", {}, batch.step.detail), batch.note && h("p", {}, batch.note)),
    h("div.actions", {}, buttons));
}

export const skippedNote = ({ state, actions }) => {
  const skipped = state.photos.filter((photo) => photo.status === "skipped");
  return skipped.length > 0 && h("div.note", {}, icon("warn"),
    h("span", {}, skipped.length === 1
      ? "Labelen, du sprang over, står i filen med en kommentar."
      : `De ${skipped.length} labels, du sprang over, står i filen med en kommentar.`),
    button(skipped.length === 1 ? "Gennemse den nu" : "Gennemse dem nu", () => actions.open(skipped[0].id), { kind: "small", key: "skipped" }));
};

// ---- The start -----------------------------------------------------------------------

export const startNews = ({ state, actions }) => {
  const { engine, waiting, opening } = state;
  if (engine.state === "failed") {
    return h("div.note", { role: "alert" }, icon("warn"),
      h("span", {}, h("b", {}, "Label Miner kan ikke læse labels lige nu."),
        ` Prøv igen. Hjælper det ikke, så installér Label Miner igen. Fejlen var: ${engine.message}`),
      button("Prøv igen", () => actions.loadAgain(), { kind: "small" }));
  }
  const text = opening ? "Åbner billederne…"
    : waiting ? `${waiting.name} med ${count(waiting.photos, "billede", "billeder")} læses om et øjeblik…`
      : engine.state === "loading" ? "Starter tekstgenkendelsen… Du kan godt vælge billeder nu." : "";
  return h("p.start-news", { role: "status" }, text && h("i.spinner"), text);
};

// ---- Settings ------------------------------------------------------------------------

export function settingsView({ state, actions }) {
  const { settings } = state;
  const toggle = (key, title, detail) => h("label.setting", {},
    h("span", {}, h("b", {}, title), h("small", {}, detail)),
    h("input.switch", { type: "checkbox", role: "switch", key, checked: settings[key], onchange: (event) => actions.change(key, event.target.checked) }));
  const choice = (value, title, detail) => h("label.setting.choice", {},
    h("input", { type: "radio", name: "look", key: `look-${value}`, checked: settings.look === value, onchange: () => actions.change("look", value) }),
    h("span", {}, h("b", {}, title), h("small", {}, detail)));
  const appearance = (value, title) => h("label", {},
    h("input", { type: "radio", name: "appearance", key: `appearance-${value}`, checked: settings.appearance === value, onchange: () => actions.change("appearance", value) }), title);
  const section = (title, ...content) => h("section", {}, h("h2", {}, title), content);
  return {
    frame: ({ head: top, body }) => h("div.window.settings", {}, top, body),
    regions: {
      head: () => h("header.head", {},
        h("button.button.only-icon", { type: "button", key: "back", title: "Tilbage (Esc)", "aria-label": "Tilbage", onclick: () => actions.closeSettings() }, icon("back")),
        h("h1", {}, "Indstillinger")),
      body: () => h("div.settings-scroll", { "data-scroll": "settings" }, h("div.settings-page", {},
        section("Design",
          choice("label", "Label", "Labelen vises, som den ser ud, og du retter direkte på den."),
          choice("native", "Classic", "Alle labels står i en liste, og du retter i felter."),
          h("div.setting", {}, h("span", {}, h("b", {}, "Lyst eller mørkt"), h("small", {}, "Auto følger computeren.")),
            h("div.segments", { role: "radiogroup", "aria-label": "Lyst eller mørkt" },
              appearance("system", "Auto"), appearance("light", "Lyst"), appearance("dark", "Mørkt")))),
        section("Excel-filen",
          toggle("save_excel", "Gem Excel-filen automatisk", "Når alle labels er gennemset, og igen, når du retter noget."),
          toggle("open_excel", "Åbn Excel-filen, når den er gemt", "Kun første gang, den bliver gemt."),
          h("div.setting", {}, h("span", {}, h("b", {}, "Gem i"), h("small", {}, settings.export_folder || "Samme mappe som billederne eller ZIP-filen")),
            settings.export_folder && button("Ved billederne", () => actions.change("export_folder", ""), { kind: "small quiet" }),
            button("Vælg mappe…", () => actions.chooseExportFolder(), { kind: "small", key: "export-folder" })),
          toggle("stk_from_antal", "Brug labelens Antal som STK", "Ellers tæller hvert billede som ét styk.")),
        section("Hjemmesiden",
          toggle("shop_lookup", "Slå varerne op på hjemmesiden", "Finder navn, pris og link, mens billederne læses."),
          toggle("remember_choices", "Husk valgte varer", "Foreslår den samme vare, næste gang labelen dukker op."),
          h("div.setting", {}, h("span", {}, h("b", {}, "Huskede varer"), h("small", {}, state.remembered ? count(state.remembered, "vare", "varer") : "Ingen endnu")),
            button("Glem alle…", () => actions.forget(), { kind: "small", key: "forget", disabled: !state.remembered }))),
        state.batch && h("p.hint", {}, `${state.batch.name} er læst med de indstillinger, du havde. Ændringer i det, der læses og gemmes, gælder fra de næste billeder.`),
        h("section.about", {}, button("Vejledning", () => actions.manual(), { kind: "small" }), h("span", {}, `Label Miner ${state.version}`)))),
    },
  };
}
