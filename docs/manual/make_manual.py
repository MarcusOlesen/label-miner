"""Builds the Danish user manual, docs/Label-Miner-Vejledning.pdf.

    python docs/manual/make_manual.py            # new screenshots + PDF
    python docs/manual/make_manual.py --no-shots # reuse existing screenshots

The screenshots come from screenshots.py, which drives the real app on the
fixture photos, and the example rows are the app's own export of them, so the
manual shows the program as it is. The PDF is kept in git, so the installers
can be built without taking screenshots: build it again after changing how
the program looks or works. The page design is shared
with the Label Printer manual (manual_style.py). The installer
(packaging/installer.iss) includes the PDF, and the "? Hjælp" buttons open it.
"""

import argparse
import json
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
    CELL,
    GAP,
    H2,
    KICKER,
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
    toc_table,
    two_col,
)  # fmt: skip
from screenshots import SHOTS  # noqa: E402

from label_miner.config import APP_VERSION, EXCEL_COLUMNS, MANUAL_NAME  # noqa: E402
from label_miner.ui.theme import DARK  # noqa: E402

M.use_screenshots(SHOTS)
OUT = demo_data.ROOT / "docs" / MANUAL_NAME
DOWNLOADS = "https://github.com/MarcusOlesen/label-miner/releases/latest"
ROWS_FILE = SHOTS / "export_rows.json"
COMMENTS_COLUMN = EXCEL_COLUMNS[7]
W = M.CONTENT_W
num = Num


def framed_fit(name, max_w, max_h):
    """A framed screenshot as large as fits in max_w x max_h; returns (flowable, width)."""
    w, h = PILImage.open(SHOTS / f"{name}.png").size
    width = min(max_w, max_h * w / h)
    return framed(name, width), width


# The review window's question box, as it looks in the app
APP_DARK = M.colors.HexColor(DARK.card)
APP_ORANGE = M.colors.HexColor(DARK.warning)
QUESTION = ParagraphStyle("Question", parent=M.CELL_B, textColor=APP_ORANGE, fontSize=10.5, leading=13.5)


def question_box(title, width):
    t = Table([[p(title, QUESTION)]], colWidths=[width])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), APP_DARK),
                ("LINEBEFORE", (0, 0), (0, -1), 4, APP_ORANGE),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return t


def example_pair(left, right, max_h=430):
    """Two review examples side by side: each a cropped screenshot with its
    title and numbered explanation next to it."""
    half = (W - GAP) / 2

    def one(name, title, items):
        image, image_w = framed_fit(name, half * 0.6, max_h)
        text_w = half - image_w - 16
        cell = Table([[image, [p(title, H2), callouts(items, text_w)]]], colWidths=[image_w + 16, text_w])
        cell.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        return cell

    row = Table([[one(*left), one(*right)]], colWidths=[half + GAP, half])
    row.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), GAP),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return row


SECTIONS = [
    ("oversigt", "Programmet på én side"),
    ("kort", "Sådan gør du – kort fortalt"),
    ("trin1", "Trin 1: Vælg billederne"),
    ("trin2", "Trin 2: Programmet læser labels"),
    ("trin3", "Trin 3: Gennemse labels"),
    ("vaelg", "Vælg den rigtige vare"),
    ("spoergsmaal", "Spørgsmålene – og hvad du gør"),
    ("billede", "Billedet: zoom, drej og læs igen"),
    ("trin4", "Trin 4: Excel og kopiér"),
    ("trin5", "Trin 5: Sæt ind i Google Sheets"),
    ("ret", "Ret en label bagefter"),
    ("indstillinger", "Indstillinger"),
    ("regler", "Hvornår godkender programmet selv?"),
    ("fejl", "Hvis noget går galt"),
    ("installation", "Installation og opdatering"),
]
TITLE = dict(SECTIONS)


def build_story(export_rows):
    s = []

    # ---- Front page -------------------------------------------------------------
    left = [
        # Little room to spare: the contents list fills the page
        Spacer(1, 2),
        p("VEJLEDNING", KICKER),
        front_title("Label Miner", demo_data.ICON),
        Spacer(1, 6),
        p(
            "Programmet læser labels på billederne af varerne, finder varen og prisen på "
            "hjemmesiden og laver rækkerne til Google Sheets. Du skal kun kigge på de labels, "
            "programmet er i tvivl om.",
            LEAD,
        ),
        p(
            f"Version {APP_VERSION}. Klik på et emne for at gå direkte til det. Du kan også "
            "åbne vejledningen med knappen <b>?&nbsp;Hjælp</b> i programmet.",
            SMALL,
        ),
        Spacer(1, 4),
        toc_table(SECTIONS, W - 330 - GAP - 20),
    ]
    s.append(
        two_col(
            left,
            [
                Spacer(1, 60),
                framed("13_label", 330),
                Spacer(1, 6),
                p("Programmet læser labels som denne: varenummer, varenavn, MK-ordrenummer og STAND.", SMALL),
            ],
            W - 330 - GAP,
        )
    )
    s.append(PageBreak())

    # ---- Overview -----------------------------------------------------------------
    s += section(
        TITLE["oversigt"],
        "oversigt",
        "Overblik",
        "Hovedvinduet viser én række for hvert billede. De labels, programmet er i "
        "tvivl om, gennemser du i et vindue for sig.",
    )
    img_w = 520
    s.append(
        two_col(
            framed("03_liste", img_w),
            callouts(
                [
                    (1, "<b>Resultatlisten:</b> én række pr. billede med varenavn, nummer, stand og pris."),
                    (
                        2,
                        "<b>Status:</b> <font color='#2e8b3e'><b>OK</b></font> betyder, at labelen "
                        "er klar. <font color='#b8860b'><b>Gennemse</b></font> betyder, at du skal "
                        "kigge på den. <font color='#c0392b'><b>Fejl</b></font> betyder, at billedet "
                        "ikke kunne læses, og <b>Venter</b>, at det ikke er læst endnu.",
                    ),
                    (
                        3,
                        "<b>Feltet øverst</b> siger altid, hvor langt du er, og hvad du skal gøre nu. Her er "
                        "det <b>Gennemse labels</b> – tallet viser, hvor mange der venter.",
                    ),
                    (4, "<b>? Hjælp</b> åbner denne vejledning."),
                ],
                W - img_w - GAP,
            ),
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Short version ------------------------------------------------------------
    s += section(
        TITLE["kort"],
        "kort",
        "Kort fortalt",
        "Det er alt, du skal gøre til hverdag. Detaljerne står på de næste sider.",
    )
    steps = [
        (
            "Hent billederne",
            "Hent mappen med billeder fra Google Drive. Den kommer som en "
            "<b>ZIP-fil</b> – den skal ikke pakkes ud.",
        ),
        (
            "Vælg ZIP-filen",
            "Åbn Label Miner, og klik på <b>Vælg billeder eller ZIP-fil</b> – eller træk "
            f"ZIP-filen ind i vinduet. {link('trin1', 'Se trin 1')}",
        ),
        (
            "Vent",
            "Programmet læser alle labels og finder priserne selv. De fleste får status "
            f"<b>OK</b>. {link('trin2', 'Se trin 2')}",
        ),
        (
            "Gennemse",
            "Klik på <b>Gennemse labels</b>. Læs spørgsmålet øverst, ret eller vælg, og tryk "
            f"<b>Godkend og næste</b>. {link('trin3', 'Se trin 3')}",
        ),
        (
            "Excel",
            "Når alle er gennemset, gemmes Excel-filen automatisk i samme mappe som ZIP-filen. "
            f"Klik på <b>Kopiér resultat</b>. {link('trin4', 'Se trin 4')}",
        ),
        (
            "Google Sheets",
            "Klik i kolonne A i den første tomme række i arket, og tryk <b>Ctrl+V</b> (<b>⌘V</b> på Mac). "
            f"{link('trin5', 'Se trin 5')}",
        ),
    ]
    rows = [
        [
            num(i + 1, 26),
            p(f"<b>{t}</b>", ParagraphStyle("st", parent=BODY, fontSize=13.5, leading=17)),
            p(txt, BODY),
        ]
        for i, (t, txt) in enumerate(steps)
    ]
    t = Table(rows, colWidths=[40, 150, W - 190])
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, M.RULE),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    s.append(t)
    s.append(Spacer(1, 14))
    s.append(
        note(
            "<b>Programmet gætter aldrig en pris.</b> Er det bare en smule i tvivl om varen "
            "eller prisen, spørger det dig i stedet. Når arket er udfyldt, laver du etiketterne "
            "i Label Printer som altid."
        )
    )
    s.append(PageBreak())

    # ---- Step 1 ---------------------------------------------------------------------
    s += section(
        TITLE["trin1"],
        "trin1",
        "Trin 1",
        "Vælg ZIP-filen fra Google Drive – eller vælg selv de billeder, der skal læses.",
    )
    img_w = 505
    s.append(
        two_col(
            framed("01_start", img_w),
            [
                callouts(
                    [
                        (
                            1,
                            "<b>Vælg billeder eller ZIP-fil</b> åbner et vindue, hvor du vælger ZIP-filen "
                            "(eller flere billeder).",
                        ),
                        (
                            2,
                            "Du kan også <b>trække</b> ZIP-filen ind i vinduet – eller slippe den på "
                            "Label Miner-ikonet på skrivebordet, så starter programmet med den.",
                        ),
                        (3, "<b>? Hjælp</b> åbner denne vejledning."),
                        (
                            4,
                            "<b>⚙</b> viser indstillingerne: om og hvor Excel-filen gemmes, STK, "
                            "opslag på hjemmesiden, huskede varer og lyst eller mørkt udseende. Se "
                            "siden <i>Indstillinger</i>.",
                        ),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "ZIP-filen skal ikke pakkes ud. Excel-filen gemmes senere i samme mappe som "
                    "ZIP-filen og får mappens navn, fx <i>24-9.xlsx</i>."
                ),
                Spacer(1, 8),
                p("Programmet kan læse billeder fra iPhone (HEIC), JPG og PNG.", SMALL),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Step 2 -----------------------------------------------------------------------
    s += section(
        TITLE["trin2"], "trin2", "Trin 2", "Programmet læser billederne selv – et par sekunder pr. billede."
    )
    img_w = 505
    s.append(
        two_col(
            framed("02_laeser", img_w),
            [
                callouts(
                    [
                        (
                            1,
                            "<b>Feltet øverst</b> viser, hvor mange billeder der er læst, og cirka hvor lang "
                            "tid der er tilbage.",
                        ),
                        (
                            2,
                            "<b>Listen</b> har alle billederne fra starten og bliver udfyldt, efterhånden "
                            "som de bliver læst.",
                        ),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "Du kan begynde at gennemse labels, mens programmet stadig læser. Knappen "
                    "<b>Gennemse labels</b> dukker op, så snart der er noget at kigge på."
                ),
                Spacer(1, 8),
                p(
                    "Den allerførste gang programmet startes efter en installation, kan det tage et "
                    "par minutter, før det er klar.",
                    SMALL,
                ),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Step 3 -------------------------------------------------------------------------
    s += section(
        TITLE["trin3"],
        "trin3",
        "Trin 3",
        "Klik på <b>Gennemse labels</b>. Vinduet viser én label ad gangen – billedet til "
        "venstre og det, programmet har læst, til højre.",
    )
    img_w = 520
    s.append(
        two_col(
            framed("04_gennemse", img_w),
            callouts(
                [
                    (
                        1,
                        "<b>Spørgsmålet:</b> det eneste, du skal tage stilling til. "
                        f"{link('spoergsmaal', 'Se alle spørgsmål')}",
                    ),
                    (
                        2,
                        "<b>Hvilken vare er det?</b> Forslag fra hjemmesiden med billede og pris. "
                        f"{link('vaelg', 'Se hvordan du vælger')}",
                    ),
                    (
                        3,
                        "<b>Felterne</b> er det, du godkender. Dem med ⚠ handler spørgsmålet om, men du kan "
                        "rette dem alle.",
                    ),
                    (
                        4,
                        "<b>Godkend og næste</b> (Ctrl+Enter, på Mac ⌘+Enter) gemmer og går videre.",
                    ),
                    (
                        5,
                        "<b>Spring over</b> går videre uden at gemme. Har du rettet noget, bliver du spurgt, "
                        "om det skal gemmes.",
                    ),
                    (6, "<b>Åbn hjemmeside</b> viser varen på moebelkompagniet.dk."),
                    (7, "<b>Billedet</b> er zoomet ind på labelen."),
                    (
                        8,
                        f"<b>Knapper til billedet</b> – drej, zoom og læs igen. {link('billede', 'Se mere')}",
                    ),
                ],
                W - img_w - GAP,
            ),
            img_w,
        )
    )
    s.append(Spacer(1, 8))
    s.append(
        note(
            "Lukker du vinduet med <b>✕</b>, husker programmet, hvor du var. Tryk på "
            "<b>Gennemse labels</b> igen, så fortsætter du med den samme label – og det, du "
            "havde skrevet, står der stadig."
        )
    )
    s.append(PageBreak())

    # ---- Choosing a product ---------------------------------------------------------------
    s += section(
        TITLE["vaelg"],
        "vaelg",
        "Trin 3",
        "Er programmet i tvivl om varen, viser det forslag fra hjemmesiden. Vælg det "
        "forslag, der passer til labelen.",
    )
    image, img_w = framed_fit("05_valgt", 420, 400)
    s.append(
        two_col(
            image,
            [
                callouts(
                    [
                        (
                            1,
                            "<b>Klik på varen</b>, der passer. Den får en grøn kant og et ✓. Her er den "
                            "valgt på forhånd, fordi den har hele labelens navn.",
                        ),
                        (
                            2,
                            "<b>Varenavnet</b> bliver skiftet til navnet fra hjemmesiden – og er nummeret "
                            "på labelen tastet forkert, bliver det rettet.",
                        ),
                        (3, "<b>Prisen</b> bliver udfyldt: tilbudspris og normalpris i parentes."),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "<b>Fortryd:</b> klik på den valgte vare igen. Så står der det samme som på "
                    "labelen igen. Intet bliver gemt, før du trykker på <b>Godkend og næste</b>."
                ),
                Spacer(1, 8),
                p(
                    "Under hver vare står, om den er fundet <i>via nummer</i> (nummeret på labelen) "
                    "eller <i>via navn</i>. Er den rigtige vare ikke blandt forslagene, kan du selv "
                    "skrive navn og pris. Har du valgt en vare til den samme label før, står den "
                    "øverst med teksten <i>valgt før</i> og er valgt på forhånd. Tjek den, og godkend – "
                    "programmet godkender den aldrig selv.",
                    SMALL,
                ),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- The questions ---------------------------------------------------------------------
    s += section(
        TITLE["spoergsmaal"],
        "spoergsmaal",
        "Trin 3",
        "Øverst i vinduet står der altid ét spørgsmål. Her er, hvad de betyder.",
    )
    questions = [
        [
            "Nummer og navn passer ikke sammen",
            "Nummeret på labelen hører til en anden vare på hjemmesiden end navnet. Ofte er "
            "nummeret skrevet forkert på labelen.",
            "Passer navnet præcist til én vare, er den valgt på forhånd, og det rigtige nummer er sat ind. "
            "Kig på billedet, vælg evt. en anden vare, og godkend.",
        ],
        [
            "Er det den rigtige vare?",
            "Nummeret findes ikke på hjemmesiden (fx et leverandørnummer som <i>UE 45990201</i>), "
            "men varen er fundet via navnet.",
            "Tjek, at forslaget passer, og godkend. Er det ikke valgt på forhånd, så klik på det først.",
        ],
        [
            "Vælg den rigtige vare",
            "Varen er fundet, men navnet passer ikke præcist (fx et ord, som hjemmesiden ikke bruger).",
            "Den udgave, nummeret hører til, står øverst. Tjek den, vælg den, og godkend.",
        ],
        [
            "Delvis vare (1/2)",
            "Labelen gælder kun en del af varen, og hjemmesiden kunne ikke bekræfte varen ud fra "
            "nummer og navn. Der sættes aldrig pris, og i kommentaren står <i>OBS: delvis vare</i>.",
            "Tjek nummer og navn. Vælg gerne varen – så får den navn og link, men ingen pris.",
        ],
        [
            "Varen findes ikke på hjemmesiden",
            "Programmet fandt ingen vare ud fra hverken nummer eller navn.",
            "Tjek felterne mod billedet. Skriv prisen, hvis du kender den.",
        ],
        [
            "Skriv STAND (A, B eller C)",
            "Standen står ikke på labelen eller kunne ikke læses.",
            "Skriv standen.",
        ],
        ["Tjek STAND", "Der står noget andet end A, B eller C (fx »AP«).", "Ret den til A, B eller C."],
        [
            "Nogle felter kunne ikke læses",
            "Billedet er uskarpt, eller labelen er dækket.",
            f"Skriv felterne ud fra billedet – eller {link('billede', 'drej eller beskær')} billedet, "
            "og tryk på <b>Læs billedet igen</b>.",
        ],
    ]
    widths = [W * 0.28, W * 0.4, W * 0.32]
    data = [[p(h, M.HEAD_WHITE) for h in ("Spørgsmålet i vinduet", "Hvad betyder det?", "Gør sådan")]]
    data += [
        [question_box(q, widths[0] - 16), p(meaning, CELL), p(todo, CELL)] for q, meaning, todo in questions
    ]
    table = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 1), (-1, -2), 1.5, M.colors.white),
        ("LINEAFTER", (0, 0), (-2, -1), 3, M.colors.white),
    ]
    for i, kind in enumerate(("accent", "neutral", "good")):
        head, background = M.KINDS[kind]
        style += [("BACKGROUND", (i, 0), (i, 0), head), ("BACKGROUND", (i, 1), (i, -1), background)]
    table.setStyle(TableStyle(style))
    s.append(table)
    s.append(PageBreak())
    s += section("Sådan ser spørgsmålene ud", "eksempler", "Trin 3 – eksempler")
    s.append(
        example_pair(
            (
                "06_delvis",
                "Delvis vare",
                [
                    (1, "Labelen gælder kun en del af varen – der sættes <b>ingen pris</b>."),
                    (2, "Vælg gerne varen: den giver navn og link, men stadig ingen pris."),
                    (3, "I kommentaren står <i>OBS: delvis vare</i>."),
                ],
            ),
            (
                "07_ikke_fundet",
                "Ikke på hjemmesiden",
                [
                    (1, "Programmet fandt ingen vare ud fra hverken nummer eller navn."),
                    (2, "Tjek felterne mod billedet, og skriv prisen, hvis du kender den."),
                ],
            ),
        )
    )
    s.append(PageBreak())
    s += section("Sådan ser spørgsmålene ud", "eksempler2", "Trin 3 – eksempler")
    s.append(
        example_pair(
            (
                "08_stand",
                "Tjek STAND",
                [
                    (1, "Der står »AP« på labelen."),
                    (2, "Ret feltet til <b>A</b>, <b>B</b> eller <b>C</b>, og godkend."),
                ],
            ),
            (
                "09_via_navn",
                "Fundet via navnet",
                [
                    (1, "Nummeret er et leverandørnummer, der ikke findes på hjemmesiden."),
                    (2, "Forslaget er valgt på forhånd. Passer det, så godkend."),
                ],
            ),
        )
    )
    s.append(PageBreak())

    # ---- The photo -------------------------------------------------------------------------
    s += section(
        TITLE["billede"],
        "billede",
        "Trin 3 – billedet",
        "Knapperne under billedet ændrer kun billedet – ikke felterne.",
    )
    img_w = 505
    s.append(
        two_col(
            framed("10_billede", img_w),
            [
                callouts(
                    [
                        (1, "<b>Drej</b> billedet en kvart omgang."),
                        (2, "<b>Vis hele billedet</b> / <b>Vis labelen</b>."),
                        (
                            3,
                            "<b>Læs billedet igen</b>, når du har drejet eller beskåret det. Felterne "
                            "bliver læst forfra.",
                        ),
                        (
                            4,
                            "Under <b>Flere værktøjer</b> er der en skyder, så du kan rette "
                            "billedet præcist op.",
                        ),
                        (5, "<b>Spejl</b> og <b>Nulstil billede</b>."),
                        (6, "<b>Tekst læst fra labelen</b> – præcis det, programmet kunne læse."),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "<b>Beskær:</b> træk en firkant på billedet rundt om labelen, og tryk på "
                    "<b>Læs billedet igen</b>."
                ),
                Spacer(1, 8),
                p("Er labelen fotograferet på siden, drejer programmet den selv.", SMALL),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Step 4 -----------------------------------------------------------------------------
    s += section(
        TITLE["trin4"], "trin4", "Trin 4", "Når alle labels er gennemset, gemmes Excel-filen automatisk."
    )
    img_w = 400
    s.append(
        two_col(
            framed("11_eksport", img_w),
            [
                callouts(
                    [
                        (
                            1,
                            "<b>Excel-filen er gemt:</b> den ligger i samme mappe som ZIP-filen (eller i "
                            "mappen, du har valgt under <b>⚙</b>) og har mappens navn, fx <i>24-9.xlsx</i>.",
                        ),
                        (
                            2,
                            "<b>Kopiér resultat</b> kopierer rækkerne, så de kan sættes direkte ind i "
                            "Google Sheets (Ctrl+V, på Mac ⌘V).",
                        ),
                        (3, "<b>Åbn Excel-filen</b>, hvis du vil se den."),
                        (4, "<b>Læs flere billeder</b> går tilbage til start, klar til den næste mappe."),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "Er den samme vare fotograferet flere gange, bliver den til én række, og "
                    "<b>STK</b> er antallet af billeder. Er <i>Brug labelens Antal som STK</i> slået "
                    "til under <b>⚙</b>, tæller hvert billede i stedet som labelens Antal."
                ),
            ],
            img_w,
        )
    )
    s.append(Spacer(1, 10))
    if export_rows:
        header = export_rows[1]
        wanted = ["Varenavn", "MK Varenummer", "MK ordrenr", "STAND", "STK", COMMENTS_COLUMN]
        idx = [header.index(c) for c in wanted]
        priced = [r for r in export_rows[2:] if r[idx[-1]] and not str(r[idx[-1]]).startswith("OBS")]
        body = [[str(r[i] or "") for i in idx] for r in priced[:3]]
        s.append(p("Sådan ser rækkerne ud (uddrag fra eksemplet):", SMALL))
        s.append(
            colour_table(
                ["Varenavn", "MK varenr.", "MK ordrenr", "Stand", "STK", "Pris / kommentar"],
                body,
                [W * 0.38, W * 0.12, W * 0.11, W * 0.07, W * 0.06, W * 0.26],
                ("neutral",) * 5 + ("accent",),
            )
        )
    s.append(PageBreak())

    # ---- Step 5 -------------------------------------------------------------------------------
    s += section(
        TITLE["trin5"],
        "trin5",
        "Trin 5",
        "Når du har klikket på <b>Kopiér resultat</b>, sætter du rækkerne ind i Google Sheets – "
        "i det samme ark, som Label Printer bruger.",
    )
    img_w = 500
    s.append(
        two_col(
            framed("14_google_sheet", img_w),
            [
                callouts(
                    [
                        (
                            1,
                            "Klik i <b>kolonne A</b> i den første tomme række under de andre varer, og tryk "
                            "<b>Ctrl+V</b> (<b>⌘V</b> på Mac). Øverst kommer en række med mappens "
                            "navn (her <i>24-9</i>).",
                        ),
                        (
                            2,
                            "Derefter én række pr. vare: varenavn, MK-varenummer, MK-ordrenummer, "
                            "STAND, STK, Modtaget og prisen fra hjemmesiden.",
                        ),
                        (
                            3,
                            "<b>Varenummer</b> (A) og <b>Pris pr stk</b> (I) er tomme. Dem kender "
                            "Label Miner ikke, så de udfyldes i arket.",
                        ),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "Klik altid i <b>kolonne A</b>, før du sætter ind – ellers havner alt i de forkerte "
                    "kolonner."
                ),
                Spacer(1, 8),
                p(
                    "Rækker med <i>OBS: delvis vare</i> får ingen pris. Når arket er udfyldt, laver du "
                    "etiketterne i Label Printer (se dens egen vejledning).",
                    SMALL,
                ),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Editing afterwards -----------------------------------------------------------------
    s += section(
        TITLE["ret"],
        "ret",
        "Bagefter",
        "Opdager du en fejl, når alt er gennemset, så <b>dobbeltklik på rækken</b> i "
        "listen. Den åbner i et vindue for sig.",
    )
    img_w = 570
    s.append(
        two_col(
            framed("12_rediger", img_w),
            [
                callouts(
                    [
                        (
                            1,
                            "<b>Gem ændringer</b> gemmer rettelsen, og Excel-filen bliver opdateret med "
                            "det samme.",
                        ),
                        (2, "<b>Luk</b> lukker uden at gemme. Har du rettet noget, bliver du spurgt først."),
                    ],
                    W - img_w - GAP,
                ),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Settings ------------------------------------------------------------------------------
    s += section(
        TITLE["indstillinger"],
        "indstillinger",
        "Indstillinger",
        "Klik på <b>⚙</b> øverst til venstre på startskærmen. Indstillingerne vises i det samme "
        "vindue, og med pilen <b>←</b> (eller Esc) kommer du tilbage. Ændringer gemmes med det samme "
        "og huskes til næste gang. I parentes står, om indstillingen fra starten er slået til eller fra.",
    )
    img_w = 330
    s.append(
        two_col(
            framed("15_indstillinger", img_w),
            [
                callouts(
                    [
                        (
                            1,
                            "<b>Gem Excel-filen automatisk</b> (til): filen gemmes, når alle labels er "
                            "gennemset. Slår du den fra, gemmes der ingen fil – brug så "
                            "<b>Kopiér resultat</b>.",
                        ),
                        (
                            2,
                            "<b>Gem i:</b> filen gemmes i samme mappe som ZIP-filen. Med "
                            "<b>Vælg mappe…</b> kan du vælge en fast mappe, fx et fælles drev, og "
                            "<b>✕</b> skifter tilbage. Findes mappen ikke, gemmes filen ved ZIP-filen.",
                        ),
                        (
                            3,
                            "<b>Åbn Excel-filen, når den er gemt</b> (fra): filen åbnes, første gang den "
                            "gemmes. Er den åben i Excel, når du retter en label bagefter, kan den ikke "
                            "gemmes: luk den, og tryk på <b>Gem igen</b>.",
                        ),
                        (
                            4,
                            "<b>Brug labelens Antal som STK</b> (fra): hvert billede tæller som labelens "
                            "Antal i stedet for 1. Brug den, når du tager ét billede pr. label. Feltet "
                            "Antal vises kun i gennemse-vinduet, når indstillingen er slået til.",
                        ),
                        (
                            5,
                            "<b>Slå varer op på hjemmesiden automatisk</b> (til): programmet finder pris "
                            "og link, mens billederne læses. Slår du den fra, bruges hjemmesiden ikke, og "
                            "labels får ingen pris. Knappen <b>Søg på hjemmesiden igen</b> virker stadig.",
                        ),
                        (
                            6,
                            "<b>Husk valgte varer</b> (til): en vare, du vælger til en label, foreslås "
                            "først næste gang. <b>Glem alle</b> sletter de huskede valg.",
                        ),
                        (
                            7,
                            "<b>Lyst eller mørkt</b>: programmet ser ud, som computeren er sat til, "
                            "medmindre du vælger <b>Lyst</b> eller <b>Mørkt</b> her.",
                        ),
                    ],
                    W - img_w - GAP,
                ),
                note(
                    "Hold musen over <b>?</b> ved en indstilling for at se en forklaring. "
                    "Indstillingerne kan kun ændres på startskærmen, før du vælger billederne."
                ),
            ],
            img_w,
        )
    )
    s.append(PageBreak())

    # ---- Rules ---------------------------------------------------------------------------------
    s += section(
        TITLE["regler"],
        "regler",
        "Regler",
        "En label bliver kun godkendt uden dig, når programmet ikke er i tvivl. "
        "Ellers havner den i Gennemse.",
    )
    half = (W - GAP) / 2
    s.append(
        two_col(
            [
                p("Godkendes automatisk, når…", H2),
                colour_table(
                    ["Krav", "Ellers"],
                    [
                        [
                            "Alle felter er læst: nummer, navn, MK-ordrenummer og stand (og Antal på "
                            "den nye label, når <i>Brug labelens Antal som STK</i> er slået til)",
                            "et felt mangler → Gennemse",
                        ],
                        ["STAND er A, B eller C", "fx »AP« → Gennemse"],
                        ["Nummeret findes på hjemmesiden", "fx et leverandørnummer → Gennemse"],
                        [
                            "Nummeret hører til én bestemt udgave (fx en farve), og <i>alle</i> ord på "
                            "labelen passer til den",
                            "navnet passer ikke (fx et ord, som hjemmesiden ikke bruger) → Gennemse",
                        ],
                        [
                            "Delvis vare (»1/2«, »2/2«): de samme krav",
                            "men aldrig en pris – <i>OBS: delvis vare</i>",
                        ],
                    ],
                    [half * 0.55, half * 0.45],
                    ("good", "neutral"),
                ),
                Spacer(1, 8),
                p(
                    "Prisen er hjemmesidens pris: tilbudspris og normalpris i parentes, fx "
                    "<i>8.999 kr (12.999 kr)</i>.",
                    SMALL,
                ),
            ],
            [
                p("Det ser programmet bort fra", H2),
                colour_table(
                    ["På labelen", "Hvad sker der"],
                    [
                        ["»- 6 stk.« efter navnet", "Bruges ikke."],
                        ["Håndskrift, fx »1stk«", "Ignoreres."],
                        ["Andre klistermærker og tekst på kassen", "Ignoreres – kun selve labelen læses."],
                        ["Tekst under STAND, fx »(forkert vare sendt)«", "Ignoreres."],
                        ["»|« og små stavefejl fra læsningen", "Gør ikke noget, når varen bliver fundet."],
                    ],
                    [half * 0.5, half * 0.5],
                    ("neutral", "accent"),
                ),
            ],
            half,
        )
    )
    s.append(Spacer(1, 16))
    s.append(p("Status i listen", H2))
    s.append(
        colour_table(
            ["OK", "Gennemse", "Fejl"],
            [
                [
                    "Godkendt automatisk og klar til Excel.",
                    "Programmet er i tvivl. Tryk på <b>Gennemse labels</b>, og svar på spørgsmålet.",
                    "Billedet kunne ikke læses. Læs billedet igen, eller skriv felterne selv.",
                ]
            ],
            [W / 3] * 3,
            ("good", "accent", "bad"),
        )
    )
    s.append(PageBreak())

    # ---- Troubleshooting -------------------------------------------------------------------------
    s += section(TITLE["fejl"], "fejl", "Fejlfinding")
    trouble = [
        [
            "Vinduet med labels dukker ikke op",
            "Det åbner først, når du beder om det.",
            "Tryk på <b>Gennemse labels</b>.",
        ],
        [
            "Jeg lukkede gennemse-vinduet med ✕",
            "Programmet husker, hvor du var.",
            "Tryk på <b>Gennemse labels</b> – du fortsætter, hvor du slap.",
        ],
        [
            "»Excel-filen er ikke gemt«",
            "Filen er åben i Excel, og så kan den ikke ændres.",
            "Luk den i Excel, og tryk på <b>Gem igen</b>.",
        ],
        [
            "Der er ingen billeder i gennemse-vinduet",
            "Programmets midlertidige kopi af billederne er blevet slettet.",
            "Luk Label Miner, og vælg ZIP-filen igen.",
        ],
        [
            "»Kunne ikke søge på hjemmesiden«",
            "Ingen internetforbindelse, eller hjemmesiden afviste programmet et øjeblik. Står der "
            "»Permission denied«, blokerer et antivirusprogram eller en firewall Label Miner.",
            "Tjek forbindelsen, vent et minut, og tryk på <b>Søg på hjemmesiden igen</b>. Ved "
            "»Permission denied«: tillad Label Miner i antivirusprogrammet eller firewallen.",
        ],
        [
            "Prisen mangler",
            "Varen blev ikke fundet sikkert – programmet gætter ikke.",
            f"Vælg varen, eller skriv prisen. {link('spoergsmaal', 'Se spørgsmålene')}",
        ],
        [
            "En forkert vare blev godkendt",
            "Et forkert forslag blev valgt.",
            f"Dobbeltklik på rækken, og ret den. {link('ret', 'Se hvordan')}",
        ],
        [
            "Rækkerne havnede i de forkerte kolonner i Google Sheets",
            "Der var ikke klikket i kolonne A, før der blev sat ind.",
            f"Fortryd (Ctrl+Z, på Mac ⌘Z), klik i kolonne A, og sæt ind igen. {link('trin5', 'Se trin 5')}",
        ],
        [
            "Mange labels skal gennemses",
            "Billederne er uskarpe, eller labels er dækket.",
            "Tag billedet lige på, skarpt og med hele labelen.",
        ],
        [
            "Programmet er langsomt første gang",
            "Windows tjekker de nye filer efter installation.",
            "Vent et par minutter. Næste gang går det hurtigt.",
        ],
    ]
    s.append(
        colour_table(
            ["Det sker", "Hvorfor", "Gør sådan"],
            trouble,
            [W * 0.3, W * 0.36, W * 0.34],
            ("bad", "neutral", "good"),
        )
    )
    s.append(PageBreak())

    # ---- Installation -----------------------------------------------------------------------------
    s += section(
        TITLE["installation"],
        "installation",
        "Til nye computere",
        f"Den nyeste version ligger altid på <link href='{DOWNLOADS}' color='#0B5CAD'>"
        "github.com/MarcusOlesen/label-miner/releases/latest</link>. Der skal ikke installeres andet.",
    )
    half = (W - GAP) / 2
    s.append(
        two_col(
            [
                p("Første gang på Windows", H2),
                callouts(
                    [
                        (1, "Hent <b>Label-Miner-Setup.exe</b> fra siden, og dobbeltklik på den."),
                        (
                            2,
                            "Siger Windows »Windows beskyttede din pc«, så klik på <b>Flere oplysninger</b> "
                            "og derefter på <b>Kør alligevel</b>. Advarslen kommer, fordi programmet er "
                            "lavet specielt til butikken og ikke er købt færdigt. Det er helt normalt.",
                        ),
                        (3, "Klik dig gennem installationen. Der kræves ikke administratoradgangskode."),
                        (
                            4,
                            "Start programmet med ikonet <b>Label Miner</b> på skrivebordet eller i "
                            "Start-menuen.",
                        ),
                    ],
                    half,
                ),
                Spacer(1, 6),
                note("Programmet skal have <b>internet</b> for at finde priserne på hjemmesiden."),
            ],
            [
                p("Opdatering på Windows", H2),
                p(
                    "Hent og kør den nye <b>Label-Miner-Setup.exe</b> på samme måde. Den erstatter den "
                    "gamle version – du skal ikke afinstallere først, og dine indstillinger bliver husket."
                ),
                Spacer(1, 8),
                p("På en Mac (med Apple-chip: M1 eller nyere)", H2),
                callouts(
                    [
                        (
                            1,
                            "Hent <b>Label-Miner-Mac.dmg</b> fra siden, åbn den, og træk <b>Label Miner</b> "
                            "over i <b>Programmer</b>.",
                        ),
                        (
                            2,
                            "Første gang siger Mac'en, at den ikke kan kontrollere programmet. Klik på "
                            "<b>Færdig</b>, åbn <b>Systemindstillinger → Anonymitet &amp; sikkerhed</b>, rul "
                            "ned, og klik på <b>Åbn alligevel</b>. Det skal kun gøres én gang.",
                        ),
                        (3, "Opdatering: gør det samme, og sig ja til at erstatte den gamle."),
                    ],
                    half,
                ),
            ],
            half,
        )
    )
    return s


def build_pdf() -> Path:
    rows = json.loads(ROWS_FILE.read_text(encoding="utf-8")) if ROWS_FILE.exists() else []
    return M.build_document(
        OUT,
        lambda: build_story(rows),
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

        _, rows = screenshots.take_all()
        ROWS_FILE.write_text(json.dumps(rows, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"wrote {build_pdf()}")


if __name__ == "__main__":
    main()
