// The photo of the label being reviewed: zoomed in on the label, and turned,
// mirrored or cut by the user before "Læs billedet igen". Nothing is done to the
// photo here - the edit is described by numbers, which photo_edit.PhotoEdit
// carries out on the original.

import { h, icon, put } from "./dom.js";

const ROOM = 0.12; // around the label, as a part of its size
const SMALLEST_CROP = 12; // pixels on the screen: less is a click, not a drag

export class PhotoView {
  // onReread(edit) is called by "Læs billedet igen"
  constructor({ onReread }) {
    this.onReread = onReread;
    this.image = h("img", { alt: "Billede af labelen", draggable: "false" });
    this.image.addEventListener("load", () => this.loaded());
    this.image.addEventListener("error", () => this.failed());
    this.cut = h("div.photo-cut", { hidden: true });
    this.message = h("p.photo-message");
    this.stage = h("div.photo-stage", {
      onpointerdown: (e) => this.startCut(e), onpointermove: (e) => this.moveCut(e),
      onpointerup: (e) => this.endCut(e), onpointercancel: (e) => this.endCut(e),
      ondblclick: () => this.toggleWhole(),
    }, this.image, this.cut, this.message);
    this.panel = h("div.photo-panel", { hidden: true });
    this.tools = h("div.photo-tools", { role: "toolbar", "aria-label": "Billedet" });
    this.element = h("div.photo", {}, this.stage, h("div.photo-bar", {}, this.panel, this.tools));
    new ResizeObserver(() => this.draw()).observe(this.stage);
    this.reset({});
  }

  reset({ turn = 0, mirror = false, fromOriginal = false } = {}) {
    Object.assign(this, { turn, mirror, crop: null, fromOriginal, whole: false, drag: null });
  }

  // label: see BatchSession.open. source(label, fromOriginal) is its address
  show(label, source) {
    const same = this.label?.id === label.id && this.revision === label.reading;
    this.label = label;
    this.source = source;
    if (same) return;
    this.revision = label.reading;
    this.reset();
    this.panel.hidden = true;
    this.load();
  }

  load() {
    this.ready = false;
    this.image.style.visibility = "hidden";
    // An iPhone photo takes a second or two to open
    this.message.textContent = "Henter billedet…";
    const address = this.source(this.label, this.fromOriginal);
    if (this.image.getAttribute("src") === address) this.loaded();
    else this.image.src = address;
    this.drawTools();
  }

  loaded() {
    if (!this.image.naturalWidth) return;
    this.ready = true;
    this.image.style.visibility = "";
    this.message.textContent = "";
    this.draw();
    this.drawTools();
  }

  failed() {
    this.message.textContent = "Billedet kan ikke vises. Det kan være flyttet eller slettet.";
  }

  get box() {
    return this.fromOriginal ? null : this.label?.box;
  }

  get edited() {
    return this.turn !== 0 || this.mirror || this.crop !== null || this.fromOriginal;
  }

  // ---- Geometry: the photo's pixels -> the turned photo -> the screen ------

  get turned() {
    const [w, h] = [this.image.naturalWidth, this.image.naturalHeight];
    const angle = (this.turn * Math.PI) / 180;
    const [cos, sin] = [Math.cos(angle), Math.sin(angle)];
    const width = Math.abs(w * cos) + Math.abs(h * sin);
    const height = Math.abs(w * sin) + Math.abs(h * cos);
    const flip = this.mirror ? -1 : 1;
    // x' = a x + c y + e, y' = b x + d y + f, as in CSS's matrix()
    const [a, b, c, d] = [cos * flip, sin * flip, -sin, cos];
    const e = width / 2 - (a * w) / 2 - (c * h) / 2;
    const f = height / 2 - (b * w) / 2 - (d * h) / 2;
    return { width, height, matrix: [a, b, c, d, e, f] };
  }

  // What to show, in the turned photo's pixels
  visible({ width, height, matrix: [a, b, c, d, e, f] }) {
    if (this.whole || !this.box) return [0, 0, width, height];
    const [w, h] = [this.image.naturalWidth, this.image.naturalHeight];
    const [left, top, right, bottom] = this.box;
    const corners = [[left, top], [right, top], [left, bottom], [right, bottom]]
      .map(([x, y]) => [a * x * w + c * y * h + e, b * x * w + d * y * h + f]);
    const xs = corners.map((p) => p[0]), ys = corners.map((p) => p[1]);
    const room = ROOM * Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
    return [
      Math.max(0, Math.min(...xs) - room), Math.max(0, Math.min(...ys) - room),
      Math.min(width, Math.max(...xs) + room), Math.min(height, Math.max(...ys) + room),
    ];
  }

  draw() {
    if (!this.ready) return;
    const { clientWidth, clientHeight } = this.stage;
    if (!clientWidth || !clientHeight) return;
    const turned = this.turned;
    const [left, top, right, bottom] = this.visible(turned);
    const scale = Math.min(clientWidth / (right - left), clientHeight / (bottom - top));
    const x = clientWidth / 2 - ((left + right) / 2) * scale;
    const y = clientHeight / 2 - ((top + bottom) / 2) * scale;
    const [a, b, c, d, e, f] = turned.matrix;
    this.image.style.transform = `matrix(${[a, b, c, d].map((v) => v * scale)},${e * scale + x},${f * scale + y})`;
    this.place = { x, y, scale, width: turned.width, height: turned.height };
    this.cut.hidden = !this.crop;
    if (this.crop) {
      const [l, t, r, u] = this.crop;
      Object.assign(this.cut.style, {
        left: `${x + l * turned.width * scale}px`, top: `${y + t * turned.height * scale}px`,
        width: `${(r - l) * turned.width * scale}px`, height: `${(u - t) * turned.height * scale}px`,
      });
    }
  }

  // ---- Cutting: drag on the photo ------------------------------------------

  at(event) {
    const { left, top } = this.stage.getBoundingClientRect();
    const { x, y, scale, width, height } = this.place;
    const part = (value) => Math.min(1, Math.max(0, value));
    return [part((event.clientX - left - x) / scale / width), part((event.clientY - top - y) / scale / height)];
  }

  startCut(event) {
    if (!this.ready || event.button !== 0) return;
    this.drag = { from: this.at(event), x: event.clientX, y: event.clientY, moved: false };
    this.stage.setPointerCapture(event.pointerId);
  }

  moveCut(event) {
    if (!this.drag) return;
    const far = Math.max(Math.abs(event.clientX - this.drag.x), Math.abs(event.clientY - this.drag.y));
    if (!this.drag.moved && far < SMALLEST_CROP) return;
    if (!this.drag.moved) this.panel.hidden = true; // it lies over the photo
    this.drag.moved = true;
    const [x1, y1] = this.drag.from, [x2, y2] = this.at(event);
    this.crop = [Math.min(x1, x2), Math.min(y1, y2), Math.max(x1, x2), Math.max(y1, y2)];
    this.draw();
  }

  endCut(event) {
    if (!this.drag) return;
    const { moved } = this.drag;
    this.drag = null;
    const { scale, width, height } = this.place;
    const tooSmall = this.crop && ((this.crop[2] - this.crop[0]) * width * scale < SMALLEST_CROP
      || (this.crop[3] - this.crop[1]) * height * scale < SMALLEST_CROP);
    if (!moved || tooSmall || event.type === "pointercancel") this.crop = null;
    this.changed();
  }

  // ---- The tools ------------------------------------------------------------

  turnBy(degrees) {
    this.turn = (((this.turn + degrees) % 360) + 360) % 360;
    this.crop = null;
    this.changed();
  }

  toggleWhole() {
    if (!this.box) return;
    this.whole = !this.whole;
    this.changed();
  }

  undo() {
    const reload = this.fromOriginal;
    this.reset();
    reload ? this.load() : this.changed();
  }

  useOriginal() {
    this.reset({ fromOriginal: true });
    this.load();
  }

  reread() {
    if (!this.ready) return;
    this.onReread({ turn: this.turn, mirror: this.mirror, crop: this.crop, from_original: this.fromOriginal });
  }

  changed() {
    this.draw();
    this.drawTools();
  }

  drawTools() {
    const tool = (key, name, label, onclick, text = "", more = {}) =>
      h("button", { type: "button", key, title: label, "aria-label": text || label, onclick, ...more }, icon(name, 18), text && h("span.word", {}, text));
    put(this.tools,
      tool("turn-left", "turnLeft", "Drej til venstre (Shift+R)", () => this.turnBy(-90)),
      tool("turn-right", "turnRight", "Drej til højre (R)", () => this.turnBy(90)),
      this.box && tool("whole", "whole", "Skift mellem labelen og hele billedet (F)", () => this.toggleWhole(),
        this.whole ? "Vis labelen" : "Hele billedet"),
      this.edited
        ? [tool("undo", "back", "Fortryd ændringerne af billedet", () => this.undo(), "Fortryd"),
          h("button.reread", { type: "button", key: "reread", onclick: () => this.reread() }, icon("reread", 18), "Læs billedet igen")]
        : h("span.photo-hint", {}, "Træk for at beskære"),
      h("span.spacer"),
      tool("more", "more", "Flere værktøjer", () => { this.panel.hidden = !this.panel.hidden; this.drawTools(); }, "",
        { "aria-expanded": String(!this.panel.hidden) }),
    );
    if (!this.panel.hidden) this.drawPanel();
  }

  drawPanel() {
    const shown = ((this.turn + 180) % 360) - 180;
    put(this.panel,
      h("label", {}, h("span", {}, "Drej lidt"),
        h("input", {
          type: "range", min: -180, max: 180, step: 1, value: shown, key: "fine-turn",
          oninput: (e) => { this.turn = (Number(e.target.value) + 360) % 360; this.crop = null; this.draw(); e.target.nextSibling.value = `${e.target.value}°`; },
          onchange: () => this.changed(),
        }), h("output", {}, `${Math.round(shown)}°`)),
      h("div.photo-panel-row", {},
        h("button", { type: "button", key: "mirror", "aria-pressed": String(this.mirror), onclick: () => { this.mirror = !this.mirror; this.crop = null; this.changed(); } }, "Spejlvend"),
        this.label.edited_photo && !this.fromOriginal
          && h("button", { type: "button", key: "original", onclick: () => this.useOriginal() }, "Brug det oprindelige billede")),
      h("div", {}, h("b", {}, "Tekst læst på labelen"),
        h("p.photo-text", {}, this.label.raw_text || "Der blev ikke læst noget.")),
    );
  }
}
