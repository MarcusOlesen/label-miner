"""The label's photo in the review window, with the tools that act on it: zoom,
rotate, mirror, crop and reading it again."""

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageOps, ImageTk

from ..system import IS_MAC
from ..util import debug_log
from .theme import FONT_BODY, palette


class PhotoView(ttk.Frame):
    """``on_reread()`` is called by "Læs billedet igen"; edited_image() is
    then the photo as the user turned and cropped it."""

    # The photo is drawn from a copy no larger than this (pixels) - a phone
    # photo is 12 megapixels, and scaling that down for every redraw made
    # resizing the window and dragging the rotation slider stutter
    PREVIEW_MAX_SIDE = 1600
    # A redraw waits this long (ms), so a burst of events - a window being
    # resized, the slider being dragged - draws once, not once per event
    RESIZE_REDRAW_DELAY = 60
    SLIDER_REDRAW_DELAY = 15

    def __init__(self, parent, on_reread):
        super().__init__(parent, padding=16)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        # A real hex value that PIL can use too: what rotating a photo leaves
        # empty blends into the backdrop instead of standing out as a frame
        self.backdrop = palette(self).background

        self.record = None
        self.original_image = None
        self.working_image = None
        self.crop_drag_start = None
        self.pending_crop_fraction = None
        self.image_bounds = None
        self.rotation_angle = 0.0
        # The label's area as fractions of the photo (found during OCR,
        # see extract_label) - shown zoomed in on by default
        self.zoom_box = None
        self.zoomed = False
        # The image as shown, made screen-sized once (see _preview_source),
        # and a redraw waiting to happen (see _schedule_redraw)
        self.preview_source = None
        self.preview_source_key = None
        self.pending_redraw = None

        self.canvas = tk.Canvas(self, background=self.backdrop, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda event: self._schedule_redraw(self.RESIZE_REDRAW_DELAY))
        self.canvas.bind("<ButtonPress-1>", self._crop_start_event)
        self.canvas.bind("<B1-Motion>", self._crop_drag_event)
        self.canvas.bind("<ButtonRelease-1>", self._crop_release_event)

        self.actions = ttk.Frame(self)
        self.actions.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        self.actions.columnconfigure(3, weight=1)
        self.turn_left = ttk.Button(self.actions, text="⟲ Drej", command=lambda: self._quarter_turn(-90))
        self.turn_left.grid(row=0, column=0, padx=(0, 8))
        self.turn_right = ttk.Button(self.actions, text="⟳ Drej", command=lambda: self._quarter_turn(90))
        self.turn_right.grid(row=0, column=1, padx=(0, 8))
        self.zoom_button = ttk.Button(self.actions, text="Vis hele billedet", command=self.toggle_zoom)
        self.zoom_button.grid(row=0, column=2, padx=(0, 8))
        self.tools_toggle = ttk.Button(self.actions, text="Flere værktøjer", command=self.toggle_tools)
        self.tools_toggle.grid(row=0, column=3, sticky="w")
        # Set apart from the buttons that only change how the photo is shown
        self.reread_button = ttk.Button(self.actions, text="Læs billedet igen", command=on_reread)
        self.reread_button.grid(row=0, column=4, padx=(8, 0))

        self.tools_visible = False
        self.tools = ttk.Frame(self)
        self.tools.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self.tools.columnconfigure(1, weight=1)
        ttk.Label(self.tools, text="Drej lidt").grid(row=0, column=0, padx=(0, 12))
        # The label has to exist before the slider: the slider's initial
        # .set(0) fires its callback at once, which updates this label
        self.rotation_label = ttk.Label(self.tools, text="0°", width=5, anchor="e")
        self.rotation_slider = ttk.Scale(
            self.tools, from_=-180, to=180, orient="horizontal", command=self._on_rotation_slider
        )
        self.rotation_slider.set(0)
        self.rotation_slider.grid(row=0, column=1, sticky="ew")
        self.rotation_label.grid(row=0, column=2, padx=(8, 12))
        self.mirror_button = ttk.Button(self.tools, text="Spejl", command=self.mirror)
        self.mirror_button.grid(row=0, column=3, padx=(0, 8))
        ttk.Button(self.tools, text="Nulstil billede", command=self.reset).grid(row=0, column=4)
        ttk.Label(
            self.tools,
            text="Træk på billedet for at beskære det, og tryk så »Læs billedet igen«.",
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=5, sticky="w", pady=(10, 0))
        ttk.Label(self.tools, text="Tekst læst fra labelen", style="Section.TLabel").grid(
            row=2, column=0, columnspan=5, sticky="w", pady=(10, 4)
        )
        self.raw_text = tk.Text(
            self.tools,
            height=3,
            wrap="word",
            state="disabled",
            font=FONT_BODY,
            background=palette(self).card,
            foreground=palette(self).text,
            relief="flat",
            highlightthickness=0,
            padx=8,
            pady=6,
        )
        self.raw_text.grid(row=3, column=0, columnspan=5, sticky="ew")
        self.tools.grid_remove()

    def load(self, record):
        """Show a label's photo: upright, and zoomed in on the label."""
        self.record = record
        self.original_image = None  # nothing to draw until the new one is read
        self.crop_drag_start = None
        self._reset_view()
        self.raw_text.configure(state="normal")
        self.raw_text.delete("1.0", tk.END)
        self.raw_text.insert("1.0", record.raw_text)
        self.raw_text.configure(state="disabled")
        self._show_image()

    def _reset_view(self):
        self.pending_crop_fraction = None
        self.rotation_angle = 0.0
        self.rotation_slider.set(0)
        self.rotation_label.configure(text="0°")
        self.zoom_box = self.record.label_box
        self.zoomed = self.zoom_box is not None
        self._update_zoom_button()

    def toggle_tools(self):
        self.tools_visible = not self.tools_visible
        if self.tools_visible:
            self.tools.grid()
            self.tools_toggle.configure(text="Færre værktøjer")
        else:
            self.tools.grid_remove()
            self.tools_toggle.configure(text="Flere værktøjer")

    def toggle_zoom(self):
        self.zoomed = not self.zoomed and self.zoom_box is not None
        self.pending_crop_fraction = None
        self._update_zoom_button()
        self._resize_image()

    def _update_zoom_button(self):
        if self.zoom_box is None:
            self.zoom_button.configure(text="Vis hele billedet", state="disabled")
        else:
            self.zoom_button.configure(
                text="Vis hele billedet" if self.zoomed else "Zoom ind på labelen", state="normal"
            )

    def _show_image(self):
        try:
            with Image.open(self.record.path) as opened:
                # Phone photos (HEIC/JPEG) commonly carry an EXIF
                # orientation tag rather than storing pixels upright -
                # without correcting for it here, the review window can
                # show (and crop/rotate) the image sideways relative to
                # how the photo actually looks.
                corrected = ImageOps.exif_transpose(opened)
                self.original_image = corrected.convert("RGB")
            # A sideways label was read turned upright (see extract_label) -
            # show it that way, which is also what label_box refers to
            turn = self.record.photo_turn
            if turn:
                self.original_image = self.original_image.rotate(turn, expand=True)
            self.working_image = self.record.working_image
            self._resize_image()
        except Exception as error:
            self.canvas.delete("all")
            self.canvas.create_text(
                20,
                20,
                anchor="nw",
                text=f"Kunne ikke vise billede:\n{error}",
                fill=palette(self).text,
            )

    def _schedule_redraw(self, delay):
        """Redraw the photo after ``delay`` ms, replacing a redraw already
        waiting - see RESIZE_REDRAW_DELAY."""
        if self.pending_redraw is not None:
            self.canvas.after_cancel(self.pending_redraw)
        self.pending_redraw = self.canvas.after(delay, self._redraw_now)

    def _redraw_now(self):
        self.pending_redraw = None
        if self.canvas.winfo_exists():  # not if the window closed meanwhile
            self._resize_image()

    def _preview_source(self):
        """display_base(), at most PREVIEW_MAX_SIDE pixels - made once for
        each photo, edit and zoom, and reused for every redraw."""
        base = self.working_image or self.original_image
        key = (base, self.zoomed, self.zoom_box)
        cached = self.preview_source_key
        if self.preview_source is None or cached is None or cached[0] is not base or cached[1:] != key[1:]:
            image = self.display_base().copy()
            image.thumbnail((self.PREVIEW_MAX_SIDE, self.PREVIEW_MAX_SIDE), Image.Resampling.LANCZOS)
            self.preview_source = image
            self.preview_source_key = key
        return self.preview_source

    def _resize_image(self, event=None):
        if self.pending_redraw is not None:
            # Drawn now: a redraw still waiting would only repeat it
            self.canvas.after_cancel(self.pending_redraw)
            self.pending_redraw = None
        if self.original_image is None:
            # <Configure> fires as soon as the canvas is created/resized -
            # including before _show_image() has loaded anything into
            # original_image (e.g. the initial layout pass right after this
            # window opens). Nothing to draw yet.
            return
        try:
            width = max(self.canvas.winfo_width(), 100)
            height = max(self.canvas.winfo_height(), 100)
            image = self._preview_source().copy()
            if self.rotation_angle:
                # Shrink the thumbnail target first so the live-rotated
                # preview (whose bounding box grows once it's off a right
                # angle) still comfortably fits the canvas. This is only
                # ever a preview - see edited_image for the one place
                # the full-resolution image actually gets rotated.
                margin = 0.75
                image.thumbnail((int(width * margin), int(height * margin)), Image.Resampling.LANCZOS)
                image = image.rotate(
                    -self.rotation_angle,
                    expand=True,
                    resample=Image.BICUBIC,
                    fillcolor=self.backdrop,
                )
            else:
                image.thumbnail((width, height), Image.Resampling.LANCZOS)
            self.preview = ImageTk.PhotoImage(image)
            canvas_width = self.canvas.winfo_width()
            canvas_height = self.canvas.winfo_height()
            left = max((canvas_width - image.width) // 2, 0)
            top = max((canvas_height - image.height) // 2, 0)
            self.image_bounds = (left, top, image.width, image.height)
            self.canvas.delete("all")
            self.canvas.create_image(left, top, image=self.preview, anchor="nw")
            if self.pending_crop_fraction:
                self._show_committed_crop_overlay()
        except Exception as error:
            # Tk swallows exceptions raised in widget callbacks, so a failed
            # redraw would look like a button that does nothing. Show it on
            # the canvas and in the status bar instead.
            debug_log(f"_resize_image fejlede: {error!r}")
            self.canvas.delete("all")
            self.canvas.create_text(
                20,
                20,
                anchor="nw",
                text=f"Kunne ikke opdatere billedvisningen:\n{error}",
                fill=palette(self).text,
            )

    def display_base(self):
        """The image as shown before rotation: the photo (or its edited
        copy), cut down to the label area while zoomed in."""
        image = self.working_image or self.original_image
        if self.zoomed and self.zoom_box:
            width, height = image.size
            left, top, right, bottom = self.zoom_box
            image = image.crop(
                (round(left * width), round(top * height), round(right * width), round(bottom * height))
            )
        return image

    def _ensure_working_image(self):
        if self.working_image is None:
            self.working_image = self.original_image.copy()
        self.record.working_image = self.working_image

    def mirror(self):
        self._ensure_working_image()
        self.working_image = self.working_image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        self.record.working_image = self.working_image
        self.pending_crop_fraction = None
        # The label area no longer matches the mirrored photo
        self.zoom_box = None
        self.zoomed = False
        self._update_zoom_button()
        self._resize_image()

    def reset(self):
        self.working_image = None
        self.record.working_image = None
        self._reset_view()
        self._resize_image()

    def edited_image(self):
        """The image actually sent for re-OCR: base image, rotated to the
        slider's angle and cropped to any pending selection. This is the
        only place a real full-resolution rotate happens - everything
        interactive (dragging the slider, dragging a crop box) works off a
        cheap thumbnail and scale-independent fractions instead."""
        # A crop drawn while zoomed in is relative to the zoomed view; with
        # no crop, the whole photo is re-read (the zoom is only for viewing)
        image = (
            self.display_base() if self.pending_crop_fraction else (self.working_image or self.original_image)
        )
        if self.rotation_angle:
            image = image.rotate(
                -self.rotation_angle,
                expand=True,
                resample=Image.BICUBIC,
                fillcolor=self.backdrop,
            )
        if self.pending_crop_fraction:
            width, height = image.size
            fx1, fy1, fx2, fy2 = self.pending_crop_fraction
            image = image.crop(
                (
                    round(fx1 * width),
                    round(fy1 * height),
                    round(fx2 * width),
                    round(fy2 * height),
                )
            )
        return image

    def _on_rotation_slider(self, value):
        self.rotation_angle = float(value)
        self.pending_crop_fraction = None
        self.rotation_label.configure(text=f"{round(self.rotation_angle)}°")
        self._schedule_redraw(self.SLIDER_REDRAW_DELAY)

    def _quarter_turn(self, delta):
        """Nudge the rotation by a quick +/-90 degrees, wrapping into the
        slider's -180..180 range. Routed through the slider's own .set()
        so it stays perfectly in sync with the slider position and reuses
        the exact same update path (_on_rotation_slider) as a manual drag."""
        new_angle = ((self.rotation_angle + delta + 180) % 360) - 180
        self.rotation_slider.set(new_angle)

    def _crop_start_event(self, event):
        if not self.image_bounds:
            return
        self.crop_drag_start = (event.x, event.y)
        self._show_crop_overlay(event.x, event.y, event.x, event.y)

    def _crop_drag_event(self, event):
        if self.crop_drag_start:
            self._show_crop_overlay(
                self.crop_drag_start[0],
                self.crop_drag_start[1],
                event.x,
                event.y,
            )

    def _crop_release_event(self, event):
        if not self.crop_drag_start or not self.image_bounds:
            self.crop_drag_start = None
            return
        start_x, start_y = self.crop_drag_start
        end_x, end_y = event.x, event.y
        self.crop_drag_start = None
        left, top, display_width, display_height = self.image_bounds
        x1 = max(min(start_x, end_x), left)
        y1 = max(min(start_y, end_y), top)
        x2 = min(max(start_x, end_x), left + display_width)
        y2 = min(max(start_y, end_y), top + display_height)
        if x2 - x1 > 5 and y2 - y1 > 5:
            # Stored as fractions (0-1) of the currently displayed image
            # rather than absolute pixels: a fraction of the rotated
            # bounding box means exactly the same region whether it's
            # measured on the small preview or the full-resolution photo,
            # so there's no scale-factor math (and no chance of it being
            # wrong) between drawing the crop and actually applying it in
            # edited_image.
            self.pending_crop_fraction = (
                (x1 - left) / display_width,
                (y1 - top) / display_height,
                (x2 - left) / display_width,
                (y2 - top) / display_height,
            )
        self._resize_image()

    def _show_committed_crop_overlay(self):
        left, top, display_width, display_height = self.image_bounds
        fx1, fy1, fx2, fy2 = self.pending_crop_fraction
        self._show_crop_overlay(
            left + fx1 * display_width,
            top + fy1 * display_height,
            left + fx2 * display_width,
            top + fy2 * display_height,
        )

    def _show_crop_overlay(self, x1, y1, x2, y2):
        """The chosen part, with the rest of the photo dimmed."""
        if not self.image_bounds:
            return
        left, top, width, height = self.image_bounds
        right, bottom = left + width, top + height
        x1, x2 = sorted(max(left, min(x, right)) for x in (x1, x2))
        y1, y2 = sorted(max(top, min(y, bottom)) for y in (y1, y2))
        self.canvas.delete("crop-overlay")
        if not IS_MAC:  # a Mac can't draw half-transparent: the rest would be all black
            for box in (
                (left, top, right, y1),
                (left, y2, right, bottom),
                (left, y1, x1, y2),
                (x2, y1, right, y2),
            ):
                self.canvas.create_rectangle(
                    *box, fill="#000000", stipple="gray50", outline="", tags="crop-overlay"
                )
        self.canvas.create_rectangle(x1, y1, x2, y2, outline="#ffffff", width=2, tags="crop-overlay")
