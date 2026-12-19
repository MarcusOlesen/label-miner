"""Builds the Danish user manual, docs/Label-Miner-Vejledning.pdf.

    python docs/manual/make_manual.py            # new screenshots + PDF
    python docs/manual/make_manual.py --no-shots # reuse existing screenshots

The first page is the five steps of everyday use, and each step has a page of
its own. What is only needed now and then comes after them.

The screenshots come from screenshots.py, which drives the real app on the
fixture photos, so the manual shows the program as it is. The PDF is kept in
git, so the installers can be built without taking screenshots: build it again
after changing how the program looks or works. The page design is shared with
the Label Printer manual (manual_style.py). The installer
(packaging/installer.iss) includes the PDF, and "Vejledning" in the app's
settings opens it.
"""

import argparse
import sys
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Spacer, Table, TableStyle

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import demo_data  # noqa: E402  (sets up the import paths)
import manual_style as M  # noqa: E402
from manual_style import (  # noqa: E402
    BODY,
    GAP,
    H2,
    LEAD,
    SMALL,
    Num,
    callouts,
    colour_table,
    framed,
    front_title,
    link,
    note,
    p,
    section,
    two_col,
)  # fmt: skip
from screenshots import SHOTS  # noqa: E402

from label_miner.config import APP_VERSION, MANUAL_NAME  # noqa: E402

M.use_screenshots(SHOTS)
OUT = demo_data.ROOT / "docs" / MANUAL_NAME
# GitHub sends these on to the newest version, whatever its number is
DOWNLOADS = "https://github.com/MarcusOlesen/label-miner/releases/latest"
WINDOWS_FILE, MAC_FILE = "Label-Miner-Setup.exe", "Label-Miner-Mac.dmg"
W = M.CONTENT_W
HALF = (W - GAP) / 2


# What everyday use is, in order: (key, title, what to do)
STEPS = [
    (
        "trin1",
        "Vælg billederne",
        "Hent mappen med billeder fra Google Drive som ZIP-fil, og træk den ind i Label Miner.",
    ),
    ("trin2", "Vent, mens labels læses", "Programmet finder selv varerne og priserne."),
    (
        "trin3",
        "Gennemse resten",
        "Klik på <b>Gennemse labels</b>. Ret det, der er forkert, og tryk på <b>Godkend</b>.",
    ),
    ("trin4", "Kopiér resultatet", "Klik på <b>Kopiér resultat</b>. Excel-filen er gemt automatisk."),
    (
        "trin5",
        "Sæt ind i Google Sheets",
        "Klik i <b>kolonne A</b> i den første tomme række, og tryk på <b>Ctrl+V</b> (<b>⌘V</b> på Mac).",
    ),
]
DETAILS = [
    ("find", "Find den rigtige vare"),
    ("spoergsmaal", "Spørgsmålene, og hvad du gør"),
    ("billede", "Drej eller beskær billedet"),
    ("ret", "Ret en label bagefter"),
    ("indstillinger", "Indstillinger"),
    ("design", "Design: Label og Classic"),
    ("taster", "Genvejstaster og regler"),
    ("fejl", "Hvis noget går galt"),
    ("installation", "Hent eller opdatér programmet"),
]
TITLE = dict(DETAILS)
STEP_TITLE = ParagraphStyle(
    "StepTitle", parent=BODY, fontName="UI-B", fontSize=13.5, leading=17, spaceAfter=0
)
STEP_TEXT = ParagraphStyle("StepText", parent=BODY, spaceAfter=0)
RIGHT = ParagraphStyle("Right", parent=SMALL, alignment=M.TA_RIGHT, spaceAfter=0)


def plain_table(rows, widths, padding, line=True, valign="MIDDLE"):
    t = Table(rows, colWidths=widths)
    style = [
        ("VALIGN", (0, 0), (-1, -1), valign),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), padding),
        ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
    ]
    if line:
        style.append(("LINEBELOW", (0, 0), (-1, -2), 0.5, M.RULE))
    t.setStyle(TableStyle(style))
    t.hAlign = "LEFT"
    return t


def page_number(key):
    return p(f'<a href="#{key}">side {M.SECTION_PAGES.get(key, "")}</a>', RIGHT)


def step_page(number, image_width, items, *more, lead=None):
    """A step with its picture, and what the numbers on the picture are."""
    key, title, what = STEPS[number - 1]
    text_width = W - image_width - GAP
    names = ("01_start", "02_laeser", "03_gennemse", "04_resultat", "05_google_sheet")
    return [
        *section(title, key, f"Trin {number}", lead or what),
        two_col(
            framed(names[number - 1], image_width),
            [callouts(list(enumerate(items, 1)), text_width), *more],
            image_width,
        ),
        PageBreak(),
    ]


def detail_page(key, picture, size, items, *more, lead=None):
    max_width, max_height = size
    w, h = PILImage.open(SHOTS / f"{picture}.png").size
    width = min(max_width, max_height * w / h)
    return [
        *section(TITLE[key], key, "Detaljer", lead),
        two_col(
            framed(picture, width),
            [callouts(list(enumerate(items, 1)), W - width - GAP), *more],
            width,
        ),
        PageBreak(),
    ]


def front_page():
    steps = [
        [
            Num(i, 26),
            [p(link(key, title), STEP_TITLE), p(what, STEP_TEXT)],
            page_number(key),
        ]
        for i, (key, title, what) in enumerate(STEPS, 1)
    ]
    rows = [[p(link(key, title), STEP_TEXT), page_number(key)] for key, title in DETAILS]
    half = (len(rows) + 1) // 2
    columns = [plain_table(part, [HALF - 70, 70], 2.5) for part in (rows[:half], rows[half:])]
    return [
        front_title("Label Miner", demo_data.ICON),
        Spacer(1, 8),
        p("Fra billeder af labels til færdige rækker i Google Sheets – i fem trin.", LEAD),
        plain_table(steps, [42, W - 112, 70], 7),
        Spacer(1, 12),
        p("Detaljer, når du får brug for dem", H2),
        two_col(*columns, HALF),
        Spacer(1, 8),
        p(
            f"Har du ikke programmet endnu? {link('installation', 'Hent den nyeste version')}. "
            "I programmet åbner du vejledningen under <b>⚙</b> → <b>Vejledning</b>.",
            SMALL,
        ),
        PageBreak(),
    ]


def step_pages():
    return [
        *step_page(
            1,
            505,
            [
                "<b>Træk ZIP-filen</b> ind i vinduet. Den skal ikke pakkes ud.",
                "Eller klik på <b>Vælg billeder…</b>, og find ZIP-filen eller billederne.",
                "<b>Vælg mappe…</b> læser alle billeder i en mappe.",
                f"<b>⚙</b> åbner {link('indstillinger', 'indstillingerne')}.",
            ],
            p("Du kan bruge billeder fra iPhone (HEIC), JPG og PNG.", SMALL),
        ),
        *step_page(
            2,
            505,
            [
                "Her står, hvor mange billeder der er læst, og hvor lang tid der er tilbage.",
                "Klik på <b>Gennemse labels</b>. Du kan godt begynde, mens resten læses.",
            ],
            note(
                "<b>Klar:</b> labelen er færdig.<br/><b>Gennemse:</b> du skal se på den.<br/>"
                "Klik på en label for at åbne den."
            ),
        ),
        *step_page(
            3,
            530,
            [
                f"<b>Læs spørgsmålet.</b> {link('spoergsmaal', 'Se alle spørgsmål')}",
                "<b>Sammenlign med billedet</b>, og ret direkte på labelen.",
                f"<b>Vælg varen</b>, der passer. {link('find', 'Find en anden vare')}",
                "<b>Prisen</b> følger med varen. Du kan også selv skrive den.",
                "<b>Godkend</b> (Enter) gemmer og viser den næste label.",
                "<b>Spring over</b> gemmer den til senere.",
                "Her ser du, hvor mange der er tilbage. Klik på et nummer for at gå til labelen.",
            ],
            lead="Ret det, der er forkert, og tryk på <b>Godkend</b>. Så kommer den næste label.",
        ),
        *step_page(
            4,
            505,
            [
                "<b>Kopiér resultat</b> kopierer alle rækkerne.",
                "<b>Excel-filen</b> ligger i samme mappe som ZIP-filen. Den hedder det samme som mappen "
                "med billederne, fx <i>24-9.xlsx</i>.",
                "<b>Åbn Excel-filen</b>, hvis du vil se den.",
                "<b>Læs flere billeder…</b> begynder på den næste mappe.",
            ],
            note(f"Er der en fejl i en række, så klik på den. {link('ret', 'Ret en label bagefter')}"),
            lead="Når alle labels er gennemset, gemmes Excel-filen automatisk.",
        ),
        *step_page(
            5,
            500,
            [
                "Klik i <b>kolonne A</b> i den første tomme række, og tryk på <b>Ctrl+V</b> "
                "(<b>⌘V</b> på Mac). "
                "Øverst kommer mappens navn.",
                "Under den kommer én række pr. vare.",
                "<b>Varenummer</b> (A) og <b>Pris pr stk</b> (I) udfylder du selv.",
            ],
            note(
                "Klik altid i <b>kolonne A</b>, før du sætter ind. Ellers havner alt i de forkerte kolonner."
            ),
            lead="Brug det samme ark som til Label Printer.",
        ),
    ]


def detail_pages():
    questions = [
        [
            "<b>Nummer og navn passer ikke sammen</b>",
            "Nummeret på labelen hører til en anden vare end navnet.",
            "Vælg den vare, der passer til billedet. Er den allerede valgt, så tjek den, og godkend.",
        ],
        [
            "<b>Er det den rigtige vare?</b>",
            "Varen er kun fundet via navnet eller kun via nummeret.",
            "Tjek, at varen passer til labelen, og godkend.",
        ],
        [
            "<b>Vælg den rigtige vare</b>",
            "Navn eller farve er ikke helt som på hjemmesiden.",
            "Vælg den vare, der passer.",
        ],
        [
            "<b>Varen findes ikke på hjemmesiden</b>",
            "Hverken nummer eller navn gav en vare.",
            f"Ret nummer og navn, hvis de er læst forkert, og {link('find', 'søg igen')}. Skriv "
            "ellers prisen selv.",
        ],
        [
            "<b>Delvis vare (1/2)</b>",
            "Labelen gælder kun en del af varen.",
            "Tjek nummer og navn, og godkend. Der kommer ingen pris på.",
        ],
        [
            "<b>Skriv STAND</b> eller <b>Tjek STAND</b>",
            "Standen mangler eller er ikke A, B eller C.",
            "Skriv A, B eller C.",
        ],
        [
            "<b>Tjek MK-ordrenummeret</b>",
            "Ordrenummeret ser forkert ud.",
            "Sammenlign med billedet, og ret det.",
        ],
        [
            "<b>Nogle felter kunne ikke læses</b> eller <b>Billedet kunne ikke læses</b>",
            "Billedet er uskarpt, eller labelen er dækket.",
            f"Skriv felterne ud fra billedet, eller {link('billede', 'beskær billedet, og læs det igen')}.",
        ],
    ]
    keys = [
        ["Enter", "Godkend"],
        ["1–9", "Vælg vare nummer 1–9. Tryk igen for at fortryde."],
        ["← →", "Forrige og næste label"],
        ["Ctrl+F", "Søg efter en vare"],
        ["R og Shift+R", "Drej billedet til højre og til venstre"],
        ["F", "Skift mellem labelen og hele billedet"],
        ["Ctrl+O", "Vælg billeder"],
        ["Ctrl+,", "Indstillinger"],
    ]
    trouble = [
        [
            "Der kommer ingen priser, eller der står »Kunne ikke søge på hjemmesiden«",
            "Tjek internetforbindelsen, vent et minut, og tryk på <b>Søg</b>. Står der »Permission "
            "denied«, så "
            "tillad Label Miner i antivirusprogrammet eller firewallen.",
        ],
        ["»Excel-filen er ikke gemt«", "Luk filen i Excel, og tryk på <b>Gem igen</b>."],
        [
            "Rækkerne havnede i de forkerte kolonner",
            f"Fortryd (Ctrl+Z, på Mac ⌘Z), klik i kolonne A, og sæt ind igen. {link('trin5', 'Se trin 5')}",
        ],
        [
            "Der står »OBS: ikke alle billeder af varen er gennemset« i en række",
            "Et af billederne af varen blev sprunget over. Klik på rækken, og gennemse det.",
        ],
        ["En forkert vare blev godkendt", f"Klik på rækken, og ret den. {link('ret', 'Se hvordan')}"],
        [
            "Der står »Godkend alligevel«",
            "Der mangler noget. Læs beskeden, og ret det, eller godkend alligevel.",
        ],
        [
            "»Billedet kan ikke vises«",
            "Billedet er flyttet eller slettet. Vælg billederne igen.",
        ],
        [
            "Mange labels skal gennemses",
            "Tag billederne lige på og tæt på, skarpt og med hele labelen.",
        ],
        ["Programmet er langsomt første gang", "Vent et par minutter. Næste gang går det hurtigere."],
    ]
    return [
        *detail_page(
            "find",
            "06_find",
            (350, 400),
            [
                "<b>Klik på varen</b>, der passer. Så udfyldes nummer, navn og pris. Klik på den igen for at "
                "fortryde.",
                "<b>Søgefeltet</b> følger labelen: Retter du nummeret eller navnet, rettes det også "
                "her. Tryk på "
                "<b>Søg</b>.",
                "Du kan også skrive noget andet i søgefeltet. Det ændrer ikke labelen. <b>Pilen</b> henter "
                "labelens egen tekst igen.",
                "<b>Åbn varen i browseren</b> viser varen på hjemmesiden. Er der ingen vare endnu, står der "
                "<b>Søg i browseren</b>.",
            ],
            note(
                "Prøv med færre ord, hvis der ikke kommer noget, fx kun <i>manhattan</i>. Findes "
                "varen ikke, så "
                "skriv selv navn og pris."
            ),
            Spacer(1, 8),
            p(
                "Står der <i>valgt før</i> ved en vare, har du valgt den til samme label en anden gang.",
                SMALL,
            ),
            lead="Er den rigtige vare ikke foreslået, så søg efter den.",
        ),
        *section(TITLE["spoergsmaal"], "spoergsmaal", "Detaljer"),
        colour_table(
            ["Spørgsmål", "Det betyder", "Gør sådan"],
            questions,
            [W * 0.29, W * 0.31, W * 0.4],
            ("accent", "neutral", "good"),
        ),
        PageBreak(),
        *detail_page(
            "billede",
            "07_billede",
            (300, 420),
            [
                "<b>Drej</b> billedet en kvart omgang, eller skift mellem labelen og hele billedet.",
                "<b>Beskær:</b> Træk en firkant rundt om labelen.",
                "Tryk på <b>Læs billedet igen</b>. Felterne bliver læst forfra. Pilen ved siden af "
                "fortryder.",
                "<b>…</b> har flere værktøjer: drej lidt, spejlvend, og se teksten, der blev læst på "
                "labelen.",
            ],
            lead="Er en label læst forkert, så hjælp programmet med at finde den på billedet.",
        ),
        *detail_page(
            "ret",
            "08_ret",
            (530, 400),
            [
                "<b>Ret</b> det, der er forkert.",
                "<b>Godkend rettelsen.</b> Excel-filen bliver opdateret med det samme.",
                "<b>Annuller</b> lukker labelen uden at godkende.",
            ],
            note("Har du allerede sat rækkerne ind i Google Sheets, så ret også rækken der."),
            lead="Klik på en række i resultatet. Så åbner labelen igen.",
        ),
        *detail_page(
            "indstillinger",
            "09_indstillinger",
            (370, 430),
            [
                f"<b>Design:</b> {link('design', 'Label eller Classic')}.",
                "<b>Lyst eller mørkt:</b> Auto følger computeren.",
                "<b>Gem Excel-filen automatisk</b> er slået til fra starten. Slår du det fra, kan du stadig "
                "kopiere resultatet.",
                "<b>Åbn Excel-filen</b>, når den gemmes første gang.",
                "<b>Gem i:</b> Vælg en fast mappe til Excel-filerne.",
                "<b>Brug labelens Antal som STK:</b> Slå det til, når du tager ét billede pr. label. Ellers "
                "tæller hvert billede som ét styk.",
                "<b>Slå varerne op på hjemmesiden</b> er slået til fra starten. Uden det kommer der ingen "
                "priser på, men du kan stadig søge.",
                "<b>Husk valgte varer</b> foreslår samme vare, næste gang du har samme label.",
                "<b>Glem alle…</b> sletter de varer, programmet har husket. Brug den, hvis det bliver ved "
                "med at foreslå noget forkert.",
                "<b>Vejledning</b> åbner denne vejledning.",
            ],
            lead="Klik på <b>⚙</b> øverst til højre. Ændringer gemmes med det samme.",
        ),
        *section(
            TITLE["design"],
            "design",
            "Detaljer",
            "Skift under <b>⚙</b> → <b>Design</b>. Trinene og knapperne er de samme i begge.",
        ),
        two_col(
            [
                framed("10_design_label", HALF),
                Spacer(1, 8),
                p("Label", H2),
                p("Du retter direkte på labelen. Numrene øverst er de labels, der skal gennemses."),
            ],
            [
                framed("11_design_classic", HALF),
                Spacer(1, 8),
                p("Classic", H2),
                p("Alle labels står i en liste til venstre. Du retter i felterne under varerne."),
            ],
            HALF,
        ),
        PageBreak(),
        *section(TITLE["taster"], "taster", "Detaljer"),
        two_col(
            [
                p("Genvejstaster", H2),
                colour_table(["Tast", "Gør"], keys, [HALF * 0.32, HALF * 0.68], ("accent", "neutral")),
                Spacer(1, 6),
                p("På Mac bruger du ⌘ i stedet for Ctrl.", SMALL),
            ],
            [
                p("En label bliver kun klar af sig selv, når", H2),
                *(
                    p(f"<font color='#2E8B3E'>✓</font>&nbsp;&nbsp;{text}")
                    for text in (
                        "nummer, navn, ordrenummer og stand er læst (og Antal på nye labels, når "
                        "<i>Brug labelens Antal som STK</i> er slået til)",
                        "standen er A, B eller C",
                        "nummeret findes på hjemmesiden, og navnet passer til det",
                    )
                ),
                Spacer(1, 8),
                p("Godt at vide", H2),
                p(
                    "<b>STK:</b> Er den samme vare fotograferet flere gange, bliver den til én "
                    "række, og STK er "
                    "antallet af billeder."
                ),
                p(
                    "<b>Pris:</b> Først tilbudsprisen, så normalprisen i parentes, fx "
                    "<i>8.999&nbsp;kr&nbsp;(12.999&nbsp;kr)</i>."
                ),
                p("<b>Delvis vare:</b> Der står <i>OBS: delvis vare</i> i stedet for en pris."),
                p("<b>Sprunget over:</b> Labelen kommer med i filen med en kommentar."),
            ],
            HALF,
        ),
        PageBreak(),
        *section(TITLE["fejl"], "fejl", "Detaljer"),
        colour_table(["Det sker", "Gør sådan"], trouble, [W * 0.4, W * 0.6], ("bad", "good")),
        PageBreak(),
    ]


def download_button(text, file):
    """A button that downloads the file from the newest release on GitHub."""
    style = ParagraphStyle("Button", parent=BODY, fontName="UI-B", textColor=M.colors.white, spaceAfter=0)
    address = f"{DOWNLOADS}/download/{file}"
    t = Table([[p(f'<a href="{address}" color="white">{text}</a>', style)]], colWidths=[HALF])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), M.ORANGE),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
            ]
        )
    )
    t.hAlign = "LEFT"
    return t


def installation_page():
    return [
        *section(
            TITLE["installation"],
            "installation",
            "Detaljer",
            "Knapperne henter altid den nyeste version fra "
            f"<link href='{DOWNLOADS}' "
            "color='#0B5CAD'>github.com/MarcusOlesen/label-miner/releases/latest</link>.",
        ),
        two_col(
            [
                download_button("Hent til Windows", WINDOWS_FILE),
                Spacer(1, 12),
                callouts(
                    [
                        (1, f"Dobbeltklik på <b>{WINDOWS_FILE}</b>, når den er hentet."),
                        (
                            2,
                            "Står der »Windows beskyttede din pc«, så klik på <b>Flere oplysninger</b> og "
                            "derefter på <b>Kør alligevel</b>.",
                        ),
                        (3, "Følg installationen. Du skal ikke bruge en administratoradgangskode."),
                        (4, "Åbn <b>Label Miner</b> fra skrivebordet eller Start-menuen."),
                    ],
                    HALF,
                ),
            ],
            [
                download_button("Hent til Mac (M1 eller nyere)", MAC_FILE),
                Spacer(1, 12),
                callouts(
                    [
                        (1, f"Åbn <b>{MAC_FILE}</b>, og træk <b>Label Miner</b> over i <b>Programmer</b>."),
                        (
                            2,
                            "Åbn Label Miner. Siger Mac'en, at den ikke kan kontrollere programmet, "
                            "så klik på "
                            "<b>Færdig</b>.",
                        ),
                        (
                            3,
                            "Åbn <b>Systemindstillinger → Anonymitet &amp; sikkerhed</b>, rul ned, "
                            "og klik på "
                            "<b>Åbn alligevel</b>. Det er kun første gang.",
                        ),
                    ],
                    HALF,
                ),
            ],
            HALF,
        ),
        Spacer(1, 12),
        note(
            "<b>Opdatering:</b> Luk Label Miner, og gør det samme igen. Den nye version erstatter "
            "den gamle, og dine "
            "indstillinger bliver husket. Du kan se din version nederst under <b>⚙</b>."
        ),
    ]


def build_story():
    return [*front_page(), *step_pages(), *detail_pages(), *installation_page()]


def build_pdf() -> Path:
    return M.build_document(
        OUT,
        build_story,
        title="Label Miner – Vejledning",
        subject=f"Brugervejledning til Label Miner {APP_VERSION}",
        footer=f"Label Miner {APP_VERSION}  ·  Vejledning",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-shots", action="store_true", help="reuse existing screenshots")
    args = parser.parse_args()
    if not args.no_shots:
        import screenshots

        screenshots.take_all()
    print(f"wrote {build_pdf()}")


if __name__ == "__main__":
    main()
