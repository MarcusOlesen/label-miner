// The page's state and what the user can do. How it looks is in the two looks
// (look-label.js, look-native.js), which draw `state` and call `actions`. What
// is right or wrong about a label is decided in Python (session.py).

import { api, Problem } from "./bridge.js";
import { count, h, put } from "./dom.js";
import { PhotoView } from "./photo.js";
import { settingsView, showSearch } from "./parts.js";
import * as labelLook from "./look-label.js";
import * as nativeLook from "./look-native.js";

const LOOKS = { label: labelLook, native: nativeLook };
// A label must be on the screen this long before it can be approved, so a key
// pressed once too often doesn't approve the next one unseen
const SEEN_MS = 400;

const state = {
  ready: false,
  mac: false,
  version: "",
  settings: {},
  remembered: 0, // how many products are remembered for a label
  engine: { state: "loading", message: "" },
  waiting: null, // a batch that begins once the text recognition is ready
  opening: false, // a zip is being opened
  batchNumber: 0,
  batch: null, // see BatchSession.overview
  photos: [], // by id, see BatchSession._summary
  queue: [], // the ids that have needed review, in the order they came
  view: "start", // start, read, review, done or settings
  before: "start", // where the settings were opened from
  stay: false, // the user is looking at all the labels of a finished batch
  label: null, // the one in review, see BatchSession.open
  fields: {}, // what its fields say now
  ownSearch: null, // what the user typed in the search bar; null: it says what the label does
  searched: "", // what was searched for last
  checks: [], // what stands in the way of approving it
  working: "", // "search" or "approve" while that is going on
  copied: false,
};

// An error in here goes in the log file: the program has no console to show it in
const report = (error) => { api.report(String(error?.stack ?? error)).catch(() => {}); };
window.addEventListener("error", (event) => report(event.error ?? event.message));
window.addEventListener("unhandledrejection", (event) => report(event.reason));

const app = document.getElementById("app");
const live = document.getElementById("live");
let places = {};
let openedAt = 0;
let photosAddress = "";

const photoAddress = (photo, options = "") =>
  `${photosAddress}/${state.batchNumber}/${photo.id}?v=${photo.reading}${options}`;

const photoView = new PhotoView({ onReread: (edit) => actions.reread(edit) });
const photoSource = (label, fromOriginal) => photoAddress(label, fromOriginal ? "&original=1" : "");

// ---- Drawing ------------------------------------------------------------------

// Each look has a function per view that gives the view's regions: {name: () =>
// elements}, in a frame of its own. Regions are drawn one at a time, so a photo
// that has been read doesn't disturb the label being typed in.
function draw(...only) {
  if (!state.ready) return;
  const name = `${state.settings.look} ${state.view}`;
  photoView.element.inert = isReading();
  const context = { state, actions, search, photo: photoView.element, photoAddress };
  const look = LOOKS[state.settings.look] ?? labelLook;
  const { frame, regions } = state.view === "settings" ? settingsView(context) : look[state.view](context);
  const fresh = app.dataset.view !== name;
  if (fresh) {
    app.dataset.view = name;
    document.documentElement.dataset.look = state.settings.look;
    places = Object.fromEntries(Object.keys(regions).map((region) => [region, h(`div.region-${region}`)]));
    app.replaceChildren(frame(places));
  }
  for (const [region, content] of Object.entries(regions)) {
    if (fresh || !only.length || only.includes(region)) put(places[region], content());
  }
  if (state.view === "review") showSearch(app, search());
  document.title = state.batch ? `${state.batch.name} – Label Miner` : "Label Miner";
}

// "Auto" follows the computer, also when it changes while the window is open
const computerIsDark = matchMedia("(prefers-color-scheme: dark)");
function showTheme() {
  const { appearance } = state.settings;
  const dark = appearance === "system" ? computerIsDark.matches : appearance === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}
computerIsDark.addEventListener("change", showTheme);

function say(text) {
  live.textContent = "";
  requestAnimationFrame(() => { live.textContent = text; });
}

// A question or a message over the window. Resolves to the number of the
// button, or null when it is closed with Escape
function ask(title, text, buttons) {
  return new Promise((resolve) => {
    const closed = () => {
      dialog.remove();
      resolve(dialog.returnValue === "" ? null : Number(dialog.returnValue));
    };
    const dialog = h("dialog", { "aria-labelledby": "dialog-title", onclose: closed },
      h("form", { method: "dialog" }, h("h2", { id: "dialog-title" }, title), h("p", {}, text),
        h("div.dialog-buttons", {}, buttons.map((label, index) =>
          h("button.button", { value: String(index), class: index === buttons.length - 1 ? "primary" : "", autofocus: index === 0 }, label)))));
    document.body.append(dialog);
    dialog.showModal();
  });
}

const tell = (title, text) => ask(title, text, ["OK"]);

// Do something, and tell the user when it couldn't be done
async function attempt(work) {
  try {
    return await work();
  } catch (problem) {
    if (!(problem instanceof Problem)) report(problem);
    await tell(problem.title ?? "Det gik galt", problem.message);
    if (problem.stale && state.view === "review" && state.label) {
      state.working = "";
      state.view = "read"; // what was typed was for a label that has changed
      await actions.open(state.label.id);
    }
    return undefined;
  }
}

// ---- What Python tells ----------------------------------------------------------

let sequence = 0;

function takeState({ batch_number, batch, waiting }) {
  if (batch_number === undefined || batch_number < state.batchNumber) return;
  const nothing = { photos: [], queue: [], label: null, batch: null, copied: false, stay: false };
  if (batch_number !== state.batchNumber || !batch) {
    Object.assign(state, nothing, { batchNumber: batch_number });
    sequence = 0;
    if (state.view !== "settings") state.view = "start";
  }
  state.waiting = waiting ?? null;
  state.opening = false;
  if (batch) takeBatch(batch);
}

// Messages can overtake each other: a photo is only replaced by a newer one
function takeBatch(batch) {
  for (const photo of batch.photos) {
    const known = state.photos[photo.id];
    if (!known || photo.revision >= known.revision) state.photos[photo.id] = photo;
    if (photo.status === "review" && !state.queue.includes(photo.id)) state.queue.push(photo.id);
  }
  if (batch.sequence < sequence) return;
  sequence = batch.sequence;
  state.batch = { ...batch, photos: undefined };
  if (!batch.settled) [state.copied, state.stay] = [false, false];
  if (state.view === "start") state.view = "read";
  if (state.view === "read" && batch.settled && !state.stay) state.view = "done";
  if (state.view === "done" && !batch.settled) state.view = "read";
}

const messages = {
  engine(engine) {
    state.engine = engine;
    draw();
  },
  opening() {
    state.opening = true;
    if (state.view === "start") draw();
  },
  started(news) {
    takeState(news);
    draw();
  },
  batch(news) {
    if (news.batch_number !== state.batchNumber) return;
    const { view, label } = state;
    takeBatch(news.batch);
    const photo = label && state.photos[label.id];
    if (view === "review" && photo.reading > label.reading && photo.status !== "reading") {
      actions.open(label.id); // it is back from "Læs billedet igen"
    } else if (view === "review") {
      draw("head", "queue");
    } else {
      draw();
      if (state.view === "done" && view !== "done") say(state.batch.step.title);
    }
  },
  problem({ title, message }) {
    state.opening = false;
    draw();
    if (title) tell(title, message);
  },
  async ask_start_over(unsaved) {
    if (!(await leaveBatch(unsaved))) return api.forget_dropped();
    const news = await attempt(() => api.start_over(true));
    if (news) takeState(news);
    draw();
  },
  async ask_close(unsaved) {
    if ((await ask("Vil du lukke Label Miner?", whatIsLost(unsaved), ["Annuller", "Luk"])) === 1) api.close();
  },
  command(name) {
    if (!document.querySelector("dialog[open]")) commands[name]?.();
  },
};

window.labelMiner = { receive: (kind, content) => messages[kind]?.(content) };

const whatIsLost = ({ name, settled }) => settled
  ? `Resultatet af ${name} er hverken gemt eller kopieret, og det forsvinder.`
  : `Du er ikke færdig med ${name}. Det, du har gennemset, forsvinder.`;

const leaveBatch = async (unsaved) =>
  (await ask("Vil du læse andre billeder?", whatIsLost(unsaved), ["Annuller", "Læs andre billeder"])) === 1;

// ---- What the user does -----------------------------------------------------------

// The label's number and name: what the fields say, but the label's own words
// where a picked product's are in the fields (LabelEdit.own_words)
function labelWords() {
  const { label, fields } = state;
  return ["mk_varenummer", "varenavn"]
    .map((key, index) => (fields[key] === label.fields[key] ? label.own_words[index] : fields[key]))
    .join(" ").trim();
}

// For parts.js: what the search bar says, and what it can do
function search() {
  const { label, fields, ownSearch } = state;
  const words = labelWords();
  const text = ownSearch ?? words;
  return {
    text,
    own: text.trim() !== words, // the user's own, not the label's
    changed: text.trim() !== "" && text.trim() !== state.searched,
    // Where the product is; a number that has been corrected is another product's
    url: label.selected !== null || fields.mk_varenummer === label.fields.mk_varenummer ? label.url : "",
  };
}

const waitingIds = () => state.queue.filter((id) => state.photos[id]?.status === "review");
const isReading = () => state.photos[state.label?.id]?.status === "reading";
const outOfReview = () => (state.batch?.settled && !state.stay ? "done" : "read");

function showLabel(label) {
  const another = state.label?.id !== label.id || state.label.reading !== label.reading;
  state.label = label;
  state.fields = { ...label.fields };
  if (another) {
    state.checks = [];
    state.ownSearch = null;
    state.searched = labelWords();
    openedAt = performance.now();
  }
  photoView.show(label, photoSource);
}

const actions = {
  async choose(folder = false) {
    if (state.batch && !(await actions.startOver())) return;
    const news = await attempt(() => (folder ? api.choose_folder_of_photos() : api.choose_photos()));
    if (news) takeState(news);
    state.opening = false;
    draw();
  },

  // Back to the start screen; false when the user would rather stay
  async startOver() {
    let news = await attempt(() => api.start_over(false));
    if (news?.ask) news = (await leaveBatch(news.ask)) && (await attempt(() => api.start_over(true)));
    if (!news) return false;
    takeState(news);
    draw();
    return true;
  },

  loadAgain: () => api.load_again(),

  // ---- Between the labels

  async open(id) {
    if (!state.photos[id] || state.photos[id].status === "reading") return;
    await actions.keep();
    const label = await attempt(() => api.open_label(state.batchNumber, id));
    if (!label) return;
    state.view = "review";
    state.working = "";
    showLabel(label);
    draw();
    // Where something is missing and there is nothing to pick, it can be typed
    // at once. The question is read aloud either way
    const missing = !label.candidates.length && label.question?.fields.find((key) => !label.fields[key]);
    app.querySelector(missing ? `[data-field="${missing}"]` : "[data-question]")?.focus({ preventScroll: true });
    app.querySelector(".queue [aria-current]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    say(label.question ? `${label.question.title}. ${label.question.detail}` : "Labelen kan rettes og godkendes.");
    // The next photo is ready when the user is
    const next = waitingIds().find((other) => other !== id);
    if (next !== undefined) new Image().src = photoAddress(state.photos[next]);
  },

  // What was typed is kept as a draft for that label
  async keep() {
    if (state.view === "review" && state.label && !isReading()) {
      await attempt(() => api.keep(state.batchNumber, state.label.id, state.fields));
    }
  },

  async review() {
    const [first] = waitingIds();
    if (first !== undefined) await actions.open(first);
  },

  async step(by) {
    const at = state.queue.indexOf(state.label?.id);
    const next = at < 0 || state.working ? undefined : state.queue[at + by];
    if (next !== undefined) await actions.open(next);
  },

  async overview() {
    await actions.keep();
    state.label = null;
    if (state.batch.settled) state.stay = true;
    state.view = outOfReview();
    draw();
  },

  // All the labels of a finished batch, or its result again
  shelf() {
    state.stay = state.view === "done";
    state.view = outOfReview();
    draw();
  },

  async next(after) {
    const at = state.queue.indexOf(after);
    const waiting = waitingIds().filter((id) => id !== after);
    const next = waiting.find((id) => state.queue.indexOf(id) > at) ?? waiting[0];
    state.label = null;
    if (next !== undefined) return actions.open(next);
    state.stay = false;
    state.view = outOfReview();
    draw();
  },

  // ---- The label

  type(key, value) {
    state.fields[key] = value;
    if (["mk_varenummer", "varenavn"].includes(key)) {
      state.ownSearch = null; // the search bar follows what is corrected
      showSearch(app, search());
    }
    if (state.checks.length) {
      state.checks = [];
      draw("checks");
    }
  },

  async pick(index) {
    if (state.working || !state.label?.candidates?.[index]) return;
    const { id } = state.label;
    const label = await attempt(() => api.pick(state.batchNumber, id, index, state.fields));
    if (!label || id !== state.label?.id) return;
    state.checks = [];
    showLabel(label);
    draw();
    say(label.selected === null ? "Ingen vare er valgt."
      : `${label.candidates[label.selected].name} er valgt. Labelen er ikke godkendt endnu.`);
  },

  // Typed in the search bar: the fields stay as they are. null: back to the label's
  typeSearch(value) {
    state.ownSearch = value;
    showSearch(app, search());
  },

  async search() {
    const text = search().text.trim();
    if (state.working || !text) return;
    const { id } = state.label;
    state.working = "search"; // the fields can't be typed in meanwhile
    draw();
    const label = await attempt(() => api.search(state.batchNumber, id, text, state.fields));
    state.working = "";
    if (label && id === state.label?.id) {
      showLabel(label);
      state.searched = text;
      state.checks = [];
      say(label.answer?.message ?? "");
    }
    draw();
  },

  async approve(confirmed = []) {
    if (state.view !== "review" || !state.label || state.working || isReading()) return;
    if (performance.now() - openedAt < SEEN_MS) return;
    const { id, revision } = state.label;
    state.working = "approve";
    const answer = await attempt(() => api.approve(state.batchNumber, id, revision, state.fields, confirmed));
    state.working = "";
    if (!answer) return;
    if (!answer.approved) {
      state.checks = answer.checks;
      draw("checks");
      const { field, title } = answer.checks[0];
      if (field) app.querySelector(`[data-field="${field}"]`)?.focus();
      say(title);
      return;
    }
    state.photos[id] = { ...state.photos[id], status: "approved" };
    await actions.next(id);
  },

  async skip() {
    if (state.view !== "review" || !state.label || state.working || isReading()) return;
    const { id, status } = state.label;
    if (!(await attempt(() => api.skip(state.batchNumber, id, state.fields)))) return;
    if (status === "review") state.photos[id] = { ...state.photos[id], status: "skipped" };
    await actions.next(id);
  },

  async reread(edit) {
    if (!state.label || state.working || isReading()) return;
    const { id } = state.label;
    if (!(await attempt(() => api.reread(state.batchNumber, id, edit)))) return;
    if (state.photos[id].reading === state.label?.reading) state.photos[id] = { ...state.photos[id], status: "reading" };
    say("Billedet læses igen.");
    draw();
  },

  openProduct: (url) => attempt(() => api.open_product(url)),
  openWebsite() {
    const { url, text } = search();
    return attempt(() => (url ? api.open_product(url) : api.search_in_browser(text)));
  },

  // ---- The result

  save: () => attempt(() => api.save(state.batchNumber)),
  openExcel: () => attempt(() => api.open_excel(state.batchNumber)),
  showExcel: () => attempt(() => api.show_excel(state.batchNumber)),

  copy: () => attempt(async () => {
    const { text } = await api.result_text(state.batchNumber);
    if (!(await toClipboard(text))) {
      throw new Problem({ title: "Kunne ikke kopiere", message: "Åbn Excel-filen, og kopiér derfra." });
    }
    await api.result_copied(state.batchNumber);
    state.copied = true;
    draw();
    say("Resultatet er kopieret.");
    setTimeout(() => { state.copied = false; if (state.view === "done") draw(); }, 2500);
  }),

  // ---- Settings

  async settings() {
    if (state.view === "settings") return actions.closeSettings();
    await actions.keep();
    state.before = state.view;
    state.view = "settings";
    draw();
    await attempt(async () => Object.assign(state, await api.remembered_choices()));
    if (state.view === "settings") draw();
  },

  closeSettings() {
    // The batch may have come further meanwhile
    if (state.before === "review" && state.label) state.view = "review";
    else state.view = state.batch ? outOfReview() : "start";
    draw();
  },

  change: (key, value) => attempt(async () => {
    state.settings = await api.change_setting(key, value);
    showTheme();
    draw();
  }),

  chooseExportFolder: () => attempt(async () => {
    state.settings = await api.choose_export_folder();
    draw();
  }),

  forget: () => attempt(async () => {
    const remembered = count(state.remembered, "vare", "varer");
    const answer = await ask("Glem huskede varer?", `Programmet har husket ${remembered}. Det kan ikke fortrydes.`, ["Annuller", "Glem alle"]);
    if (answer !== 1) return;
    Object.assign(state, await api.forget_choices());
    draw();
    say("Alle huskede varer er glemt.");
  }),

  manual: () => attempt(() => api.open_manual()),
};

async function toClipboard(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = h("textarea", { value: text, class: "sr-only", "aria-hidden": "true" });
    document.body.append(area);
    area.select();
    const copied = document.execCommand("copy");
    area.remove();
    return copied;
  }
}

// ---- Keys ---------------------------------------------------------------------------

const inReview = (work) => () => { if (state.view === "review" && state.label && !isReading()) work(); };

const commands = {
  choose: () => actions.choose(),
  choose_folder: () => actions.choose(true),
  settings: () => actions.settings(),
  manual: () => actions.manual(),
  open_excel: () => { if (state.batch?.saved) actions.openExcel(); },
  copy: () => { if (state.batch?.settled) actions.copy(); },
  approve: inReview(() => actions.approve()),
  skip: inReview(() => actions.skip()),
  turn_left: inReview(() => photoView.turnBy(-90)),
  turn_right: inReview(() => photoView.turnBy(90)),
  whole_photo: inReview(() => photoView.toggleWhole()),
  reread: inReview(() => { if (photoView.edited) photoView.reread(); }),
};

document.addEventListener("keydown", (event) => {
  if (document.querySelector("dialog[open]") || event.isComposing) return;
  const { target } = event;
  const key = event.key.toLowerCase();
  if ((state.mac ? event.metaKey : event.ctrlKey) && !event.altKey && !event.shiftKey) {
    if (key === "o" || key === ",") {
      event.preventDefault();
      key === "o" ? commands.choose() : commands.settings();
    } else if (key === "f" && state.view === "review") {
      event.preventDefault();
      app.querySelector("[data-search]")?.select();
    }
    return;
  }
  if (event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.key === "Escape" && state.view === "settings") return actions.closeSettings();
  if (state.view !== "review") return;

  if (event.key === "Enter") {
    // A button does what it says; anywhere else Enter is "Godkend"
    if (target.closest("[data-search], button, a, [role=radio]")) return;
    event.preventDefault();
    if (!event.repeat) commands.approve();
    return;
  }
  if (target.matches("input:not([type=range]), textarea")) {
    if (event.key === "Escape") target.blur();
    return;
  }
  if (target.matches("input[type=range]") && event.key.startsWith("Arrow")) return;
  const run = {
    ArrowLeft: () => actions.step(-1),
    ArrowRight: () => actions.step(1),
    r: event.shiftKey ? commands.turn_left : commands.turn_right,
    f: commands.whole_photo,
  }[event.key.length === 1 ? key : event.key] ?? (/^[1-9]$/.test(key) ? () => actions.pick(Number(key) - 1) : null);
  if (!run) return;
  event.preventDefault();
  if (!event.repeat) run();
});

// Photos are dropped anywhere in the window; Python gets their paths (see
// Api._on_drop). Here the window only shows that it will take them
let over = 0;
const dropping = (by) => {
  over = by === 0 ? 0 : Math.max(0, over + by);
  document.body.classList.toggle("dropping", over > 0);
};
document.addEventListener("dragenter", (event) => { if (event.dataTransfer?.types.includes("Files")) dropping(1); });
document.addEventListener("dragleave", () => dropping(-1));
document.addEventListener("dragover", (event) => event.preventDefault());
document.addEventListener("drop", (event) => { event.preventDefault(); dropping(0); });

// ---- Begin ---------------------------------------------------------------------------

const hello = await api.hello();
Object.assign(state, { ready: true, mac: hello.mac, version: hello.version, settings: hello.settings, remembered: hello.remembered, engine: hello.engine });
showTheme();
photosAddress = hello.photos;
document.documentElement.dataset.platform = hello.mac ? "mac" : "win";
takeState(hello);
draw();
if (hello.problem) tell(hello.problem.title, hello.problem.message);
