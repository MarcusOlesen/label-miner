"""The settings: a page of the main window, in place of the start screen, with
a back arrow (or Esc) to return - not a window of its own."""

from pathlib import Path
from tkinter import BooleanVar, StringVar, filedialog, ttk

from ..choices import save_choices
from ..settings import save_settings
from .dialogs import ask
from .next_step import count_of
from .theme import FONT_SECTION, IconButton, Tooltip, switch_style

# What the settings do, behind the ? next to them
HELP = {
    "stk_from_antal": (
        "De nye labels har feltet Antal: hvor mange stk. labelen gælder for.\n\n"
        "Slået til: hvert billede tæller som labelens Antal. Et billede af en label med "
        "»Antal: 4« giver STK 4 – tag ét billede pr. label.\n\n"
        "Slået fra: hvert billede tæller som 1 stk. – tag ét billede pr. vare.\n\n"
        "Labels uden Antal (det gamle design) tæller altid som 1."
    ),
    "save_excel": (
        "Når alle labels er gennemset, gemmes resultatet som en Excel-fil, og filen gemmes "
        "igen, hver gang du retter en label bagefter.\n\n"
        "Slået fra: der gemmes ingen fil. Brug »Kopiér resultat«, og sæt rækkerne ind i "
        "Google Sheets."
    ),
    "shop_lookup": (
        "Mens billederne læses, finder programmet hver labels vare på hjemmesiden og "
        "udfylder pris og link.\n\n"
        "Slået fra: hjemmesiden bruges ikke. Labels læses kun, uden pris, og skal kun "
        "gennemses, hvis noget på selve labelen mangler. Når du gennemser en label, kan du "
        "stadig trykke »Søg på hjemmesiden igen«."
    ),
    "remember_choices": (
        "Når du vælger en vare fra hjemmesiden til en label, husker programmet valget. Næste "
        "gang en label med samme nummer og navn skal gennemses, står varen øverst og er valgt "
        "på forhånd – du godkender stadig selv.\n\n"
        "Slået fra: intet huskes, og intet foreslås ud fra tidligere valg."
    ),
}


class SettingsPage(ttk.Frame):
    """Changes ``settings`` (see settings.DEFAULTS) in place and saves each
    change at once. ``on_appearance`` is called when the look was switched,
    ``on_close`` by the back arrow."""

    def __init__(self, parent, settings, choices, on_appearance, on_close):
        super().__init__(parent)
        self.settings = settings
        self.choices = choices
        self.on_appearance = on_appearance
        self.rows = {}  # setting -> (name label, switch or button)
        self.tooltips = {}

        header = ttk.Frame(self)
        header.pack(fill="x")
        back = IconButton(header, "", "←", 15, command=on_close)
        back.pack(side="left")
        Tooltip(back, "Tilbage (Esc)")
        ttk.Label(header, text="Indstillinger", style="Title.TLabel").pack(side="left", padx=(10, 0))

        # One column of settings, as wide as it needs - centred, rather than
        # stretched across a wide window
        self.table = ttk.Frame(self, padding=(0, 6, 0, 0))
        self.table.pack(anchor="n", pady=(4, 0))
        self.table.columnconfigure(0, minsize=300)
        self.table.columnconfigure(2, weight=1, minsize=40)

        self._section("Eksport")
        self._switch("save_excel", "Gem Excel-filen automatisk")
        self._folder_row()
        self._switch("open_excel", "Åbn Excel-filen, når den er gemt")
        self._switch("stk_from_antal", "Brug labelens Antal som STK")

        self._section("Hjemmesiden")
        self._switch("shop_lookup", "Slå varer op på hjemmesiden automatisk")
        self._switch("remember_choices", "Husk valgte varer")
        row = self._next_row()
        self.choices_count = ttk.Label(self.table, style="Muted.TLabel")
        self.choices_count.grid(row=row, column=0, columnspan=3, sticky="w", padx=(18, 0), pady=5)
        self.forget_button = ttk.Button(self.table, text="Glem alle", command=self._forget_choices)
        self.forget_button.grid(row=row, column=3, sticky="e", pady=5)

        self._section("Udseende")
        self._appearance_row()
        self.refresh()

    def _next_row(self):
        return self.table.grid_size()[1]

    def _section(self, title):
        ttk.Label(self.table, text=title.upper(), font=FONT_SECTION, style="Section.TLabel").grid(
            row=self._next_row(), column=0, columnspan=4, sticky="w", pady=(16, 2)
        )

    def _switch(self, key, text):
        """One setting: its name, a ? with what it does (see HELP), and a
        switch. Clicking the name works like clicking the switch."""
        row = self._next_row()
        name = ttk.Label(self.table, text=text, cursor="hand2")
        name.grid(row=row, column=0, sticky="w", pady=5)
        if key in HELP:
            help_icon = IconButton(self.table, "", "?", 11)
            help_icon.grid(row=row, column=1, sticky="w", padx=(2, 0), pady=5)
            self.tooltips[key] = Tooltip(help_icon, HELP[key])
        variable = BooleanVar(self, value=self.settings[key])
        switch = ttk.Checkbutton(
            self.table,
            variable=variable,
            command=lambda: self.change(key, variable.get()),
            style=switch_style(),
        )
        switch.variable = variable  # Tk forgets a variable nobody else holds on to
        switch.grid(row=row, column=3, sticky="e", pady=5)
        name.bind("<Button-1>", lambda event: switch.invoke())  # does nothing while disabled
        self.rows[key] = (name, switch)

    def _folder_row(self):
        row = self._next_row()
        name = ttk.Label(self.table, text="Gem i")
        name.grid(row=row, column=0, sticky="w", padx=(18, 0), pady=5)
        buttons = ttk.Frame(self.table)
        buttons.grid(row=row, column=1, columnspan=3, sticky="e", pady=5)
        self.folder_text = ttk.Label(buttons, style="Muted.TLabel")
        self.folder_text.pack(side="left", padx=(12, 8))
        self.folder_reset = IconButton(
            buttons, "", "×", 10, command=lambda: self.change("export_folder", "")
        )
        Tooltip(self.folder_reset, "Gem ved billederne igen")
        self.folder_button = ttk.Button(buttons, text="Vælg mappe…", command=self._choose_folder)
        self.folder_button.pack(side="left")
        self.rows["export_folder"] = (name, self.folder_button)

    def change(self, key, value):
        self.settings[key] = value
        save_settings(self.settings)
        self.refresh()

    def _appearance_row(self):
        row = self._next_row()
        ttk.Label(self.table, text="Lyst eller mørkt").grid(row=row, column=0, sticky="w", pady=5)
        choices = ttk.Frame(self.table)
        choices.grid(row=row, column=1, columnspan=3, sticky="e", pady=5)
        self.appearance = StringVar(self, value=self.settings["appearance"])

        def changed():
            self.change("appearance", self.appearance.get())
            self.on_appearance()

        self.appearance_choices = {}
        for value, text in (("system", "Som computeren"), ("light", "Lyst"), ("dark", "Mørkt")):
            choice = ttk.Radiobutton(
                choices, text=text, value=value, variable=self.appearance, command=changed
            )
            choice.pack(side="left", padx=(12 if self.appearance_choices else 0, 0))
            self.appearance_choices[value] = choice

    def refresh(self):
        """Show the details as the settings are now: the chosen folder, how
        many products are remembered, and which rows don't apply (no folder
        or opening without saving)."""
        folder = self.settings["export_folder"]
        if folder:
            self.folder_text.configure(text=folder if len(folder) <= 34 else "…" + folder[-33:])
            self.folder_reset.pack(side="left", padx=(0, 6), before=self.folder_button)
        else:
            self.folder_text.configure(text="Ved billederne")
            self.folder_reset.pack_forget()
        saving = self.settings["save_excel"]
        for key in ("export_folder", "open_excel"):
            name, control = self.rows[key]
            name.configure(style="TLabel" if saving else "Muted.TLabel")
            control.state(["!disabled"] if saving else ["disabled"])
        count = len(self.choices)
        self.choices_count.configure(
            text=f"{count_of(count, 'vare', 'varer')} husket" if count else "Ingen varer husket"
        )
        self.forget_button.state(["!disabled"] if count else ["disabled"])

    def _choose_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Gem Excel-filen i", mustexist=True)
        if folder:
            self.change("export_folder", str(Path(folder)))

    def _forget_choices(self):
        remembered = count_of(len(self.choices), "vare", "varer")
        if self.choices and ask(
            self.winfo_toplevel(),
            "Glem huskede varer?",
            f"Programmet har husket {remembered} til labels. Det kan ikke fortrydes.",
            "Glem alle",
        ):
            self.choices.clear()
            save_choices(self.choices)
            self.refresh()
