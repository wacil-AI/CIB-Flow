"""
generate_slides.py
==================
Generates the PowerPoint presentation for CIB Flow v2.0.
Usage: python generate_slides.py
"""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
import copy

# ─────────────────────────────────────────────
# Palette CIB Flow (dark corporate)
# ─────────────────────────────────────────────
C_BG      = RGBColor(0x0f, 0x11, 0x17)
C_SURFACE = RGBColor(0x1e, 0x21, 0x30)
C_ACCENT  = RGBColor(0x64, 0xff, 0xda)   # teal signature
C_BLUE    = RGBColor(0x64, 0xb5, 0xf6)
C_WHITE   = RGBColor(0xe6, 0xf1, 0xff)
C_GREY    = RGBColor(0x88, 0x92, 0xb0)
C_RED     = RGBColor(0xff, 0x44, 0x44)
C_ORANGE  = RGBColor(0xff, 0xa5, 0x00)
C_GREEN   = RGBColor(0x64, 0xff, 0xda)
C_PURPLE  = RGBColor(0xc0, 0x92, 0xff)
C_PINK    = RGBColor(0xff, 0x6b, 0x9d)   # fraude

SLIDE_W = Inches(13.33)
SLIDE_H = Inches(7.5)

prs = Presentation()
prs.slide_width  = SLIDE_W
prs.slide_height = SLIDE_H

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def blank_slide(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])

def fill_bg(slide, color=C_BG):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color

def add_rect(slide, left, top, width, height, fill_color):
    shape = slide.shapes.add_shape(1, left, top, width, height)
    shape.line.fill.background()
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    return shape

def add_text(slide, text, left, top, width, height,
             font_size=18, bold=False, color=C_WHITE,
             align=PP_ALIGN.LEFT, italic=False):
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size      = Pt(font_size)
    run.font.bold      = bold
    run.font.italic    = italic
    run.font.color.rgb = color
    run.font.name      = "Calibri"
    return txBox

def add_multiline(slide, lines, left, top, width, height, font_size=14, color=C_WHITE):
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    first = True
    for (txt, bold, col) in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(4)
        run = p.add_run()
        run.text = txt
        run.font.size      = Pt(font_size)
        run.font.bold      = bold
        run.font.color.rgb = col if col else color
        run.font.name      = "Calibri"
    return txBox

def slide_number(slide, num, total):
    add_text(slide, f"{num} / {total}",
             Inches(12.5), Inches(7.1), Inches(0.8), Inches(0.3),
             font_size=9, color=C_GREY, align=PP_ALIGN.RIGHT)

def logo_text(slide):
    add_text(slide, "CIB FLOW",
             Inches(0.35), Inches(0.12), Inches(2), Inches(0.4),
             font_size=13, bold=True, color=C_ACCENT)

def divider(slide, top=Inches(1.05)):
    add_rect(slide, Inches(0.5), top, Inches(12.33), Pt(1), C_SURFACE)

def section_title(slide, title, subtitle=None):
    add_text(slide, title,
             Inches(0.5), Inches(1.25), Inches(12), Inches(0.65),
             font_size=26, bold=True, color=C_WHITE)
    if subtitle:
        add_text(slide, subtitle,
                 Inches(0.5), Inches(1.95), Inches(12), Inches(0.4),
                 font_size=14, color=C_GREY, italic=True)

def bullet_card(slide, left, top, width, height, title, bullets,
                title_color=C_ACCENT, font_size=12.5):
    add_rect(slide, left, top, width, height, C_SURFACE)
    add_text(slide, title, left + Inches(0.18), top + Inches(0.12),
             width - Inches(0.3), Inches(0.35),
             font_size=13, bold=True, color=title_color)
    lines = [(f"▸  {b}", False, C_WHITE) for b in bullets]
    add_multiline(slide, lines,
                  left + Inches(0.18), top + Inches(0.5),
                  width - Inches(0.3), height - Inches(0.6),
                  font_size=font_size)

def kpi_box(slide, left, top, value, label, sub, color=C_ACCENT):
    add_rect(slide, left, top, Inches(2.3), Inches(1.35), C_SURFACE)
    add_rect(slide, left, top, Inches(2.3), Pt(3), color)
    add_text(slide, value, left, top + Inches(0.1),
             Inches(2.3), Inches(0.6), font_size=26, bold=True,
             color=color, align=PP_ALIGN.CENTER)
    add_text(slide, label, left, top + Inches(0.65),
             Inches(2.3), Inches(0.35), font_size=11, bold=True,
             color=C_WHITE, align=PP_ALIGN.CENTER)
    add_text(slide, sub,   left, top + Inches(1.0),
             Inches(2.3), Inches(0.3), font_size=9,
             color=C_GREY, align=PP_ALIGN.CENTER)


# ─────────────────────────────────────────────
TOTAL = 16
# ─────────────────────────────────────────────


# ══════════════════════════════════════════════
# SLIDE 1 — TITRE
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
add_rect(sl, 0, 0, SLIDE_W, SLIDE_H, RGBColor(0x0d, 0x11, 0x1e))
add_rect(sl, 0, 0, Inches(5.2), SLIDE_H, RGBColor(0x12, 0x17, 0x2a))
add_rect(sl, 0, 0, Inches(0.08), SLIDE_H, C_ACCENT)

add_text(sl, "CIB FLOW",
         Inches(0.6), Inches(1.3), Inches(8), Inches(1.4),
         font_size=72, bold=True, color=C_ACCENT)

add_text(sl, "Systeme Multi-Agent de Pilotage Financier",
         Inches(0.6), Inches(2.9), Inches(9), Inches(0.6),
         font_size=22, bold=False, color=C_WHITE)

add_text(sl, "Reconciliation Middle-Office  |  Detection Fraude CumCum  |  Venture & Risk Monitor",
         Inches(0.6), Inches(3.55), Inches(10), Inches(0.45),
         font_size=13, color=C_GREY, italic=True)

add_rect(sl, Inches(0.6), Inches(4.18), Inches(3.5), Pt(2), C_ACCENT)

add_text(sl, "CA-CIB  ·  Middle-Office & Private Equity  ·  v2.0",
         Inches(0.6), Inches(4.38), Inches(8), Inches(0.4),
         font_size=13, color=C_GREY)
add_text(sl, "Fevrier 2026",
         Inches(0.6), Inches(4.82), Inches(4), Inches(0.35),
         font_size=12, color=C_GREY)

# Agents list right panel
add_rect(sl, Inches(9.3), Inches(1.8), Inches(3.7), Inches(5.2), RGBColor(0x1e, 0x21, 0x30))
add_text(sl, "15 Agents Specialises",
         Inches(9.4), Inches(1.9), Inches(3.5), Inches(0.4),
         font_size=11, bold=True, color=C_ACCENT)
agents_list = [
    ("Front-Scanner",     C_BLUE),
    ("Back-Auditor",      C_BLUE),
    ("Mediator",          C_ACCENT),
    ("Data Integrity",    C_ACCENT),
    ("Forecasting",       C_ORANGE),
    ("Anomaly Detection", C_ORANGE),
    ("Portfolio PE",      C_PURPLE),
    ("Startup Reporter",  C_PURPLE),
    ("Report Writer",     C_GREEN),
    ("Compliance",        C_GREEN),
    ("CumCum Detector",   C_RED),
    ("Drift Monitor",     C_PINK),
]
for i, (ag, col) in enumerate(agents_list):
    add_text(sl, f"  ● {ag}",
             Inches(9.4), Inches(2.38 + i * 0.38), Inches(3.4), Inches(0.36),
             font_size=10.5, color=col, bold=(i == 10))

slide_number(sl, 1, TOTAL)


# ══════════════════════════════════════════════
# SLIDE 2 — CONTEXTE & PROBLEMATIQUE
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Contexte & Problematique",
              "Pourquoi un systeme multi-agent pour la banque d'investissement ?")
slide_number(sl, 2, TOTAL)

problems = [
    ("Reconciliation FO/BO manuelle", C_BLUE, [
        "Centaines de tickets par jour (Murex / Broadridge)",
        "Erreurs humaines : ecarts prix, quantite, trades manquants",
        "Cut-off reglement T+2 → pression temporelle critique",
        "Synchronisation entre CRM, Notion et BO non garantie",
    ]),
    ("Fraude Fiscale (CumCum)", C_RED, [
        "Arbitrage de dividendes entre entites etrangeres / francaises",
        "Retenue a la source evitee (art. 119bis CGI, ~30%)",
        "DAC6 Hallmark E3 : reporting obligatoire 30j",
        "Detecte manuellement → trop lent, risque de non-conformite",
    ]),
    ("Portefeuille PE & Reporting", C_ORANGE, [
        "KPIs startups disperses dans des fichiers Excel",
        "Pas d'alerte automatique sur les runways critiques",
        "Rapports SteerCo produits manuellement",
        "Drift des modeles de forecast non surveille",
    ]),
]

for i, (title, col, pts) in enumerate(problems):
    left = Inches(0.5 + i * 4.3)
    bullet_card(sl, left, Inches(2.55), Inches(4.1), Inches(4.5),
                title, pts, title_color=col, font_size=11.5)


# ══════════════════════════════════════════════
# SLIDE 3 — ARCHITECTURE GENERALE
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Architecture Generale — v2.0",
              "Pipeline multi-agent orchestre par LangGraph StateGraph · 15 agents specialises")
slide_number(sl, 3, TOTAL)

# Pipeline principal
pipeline = [
    ("FO\nScanner",    C_BLUE,   "Murex MX.3"),
    ("Back\nAuditor",  C_BLUE,   "Broadridge"),
    ("Mediator",       C_ACCENT, "Reconciliation"),
    ("Data\nIntegrity",C_ACCENT, "Sync <5min"),
    ("Forecasting",    C_ORANGE, "AutoETS/ARIMA"),
    ("Report\nWriter", C_GREEN,  "Groq LLM"),
    ("Compliance",     C_PURPLE, "Guardrails"),
]

box_w = Inches(1.6)
box_h = Inches(1.65)
gap   = Inches(0.18)
sx    = Inches(0.5)
y     = Inches(2.65)

for i, (name, color, sub) in enumerate(pipeline):
    x = sx + i * (box_w + gap)
    add_rect(sl, x, y, box_w, box_h, C_SURFACE)
    add_rect(sl, x, y, box_w, Pt(4), color)
    add_text(sl, name, x, y + Inches(0.12), box_w, Inches(0.7),
             font_size=11, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_text(sl, sub, x, y + Inches(0.85), box_w, Inches(0.5),
             font_size=9, color=color, align=PP_ALIGN.CENTER)
    if i < len(pipeline) - 1:
        ax = x + box_w + Inches(0.02)
        add_text(sl, "→", ax, y + Inches(0.55), gap, Inches(0.4),
                 font_size=12, color=C_GREY, align=PP_ALIGN.CENTER)

# Modules specialises (2e rang)
modules = [
    ("CumCum\nDetector",   C_RED,    "Fraude CumCum\nDAC6 · MAR"),
    ("Portfolio\nPE",      C_PURPLE, "Isolation Forest\nStartup KPIs"),
    ("Startup\nReporter",  C_PINK,   "MRR · Runway\nBurn Multiple"),
    ("Drift\nMonitor",     C_ORANGE, "PSI · MAPE\nKS-test"),
    ("Alerting",           C_BLUE,   "Teams · Email\nJira"),
]
y2 = Inches(4.55)
box_w2 = Inches(2.35)
gap2   = Inches(0.18)
sx2    = Inches(0.5)
for i, (name, color, sub) in enumerate(modules):
    x = sx2 + i * (box_w2 + gap2)
    add_rect(sl, x, y2, box_w2, Inches(1.5), C_SURFACE)
    add_rect(sl, x, y2, box_w2, Pt(4), color)
    add_text(sl, name, x, y2 + Inches(0.08), box_w2, Inches(0.55),
             font_size=11, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_text(sl, sub, x, y2 + Inches(0.65), box_w2, Inches(0.7),
             font_size=9, color=color, align=PP_ALIGN.CENTER)

# Footer contrats
add_rect(sl, Inches(0.5), Inches(6.25), Inches(12.33), Inches(0.55), C_SURFACE)
add_text(sl, "Pydantic v2 contracts stricts  ·  RunContext propage  ·  Audit lineage SQLite/PostgreSQL  ·  audit/sync_log.json  ·  audit/drift_log.json",
         Inches(0.6), Inches(6.32), Inches(12), Inches(0.4),
         font_size=10, color=C_GREY, align=PP_ALIGN.CENTER)


# ══════════════════════════════════════════════
# SLIDE 4 — MODULE RECONCILIATION MO
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Module Reconciliation Middle-Office",
              "FO (Murex) vs BO (Broadridge) · 5 types d'ecarts · Match rate automatique")
slide_number(sl, 4, TOTAL)

# Schema FO ↔ BO
add_rect(sl, Inches(0.5), Inches(2.55), Inches(3.2), Inches(1.15), RGBColor(0x12, 0x28, 0x40))
add_text(sl, "Front-Office",
         Inches(0.5), Inches(2.6), Inches(3.2), Inches(0.4),
         font_size=13, bold=True, color=C_BLUE, align=PP_ALIGN.CENTER)
add_text(sl, "Tickets Murex MX.3\n50 trades / jour\nEQUITY · RATES · FX",
         Inches(0.5), Inches(2.97), Inches(3.2), Inches(0.65),
         font_size=10.5, color=C_GREY, align=PP_ALIGN.CENTER)

add_text(sl, "→ Mediator →",
         Inches(3.8), Inches(2.75), Inches(2.3), Inches(0.55),
         font_size=15, bold=True, color=C_ACCENT, align=PP_ALIGN.CENTER)

add_rect(sl, Inches(6.2), Inches(2.55), Inches(3.2), Inches(1.15), RGBColor(0x12, 0x28, 0x40))
add_text(sl, "Back-Office",
         Inches(6.2), Inches(2.6), Inches(3.2), Inches(0.4),
         font_size=13, bold=True, color=C_BLUE, align=PP_ALIGN.CENTER)
add_text(sl, "Settlements Broadridge\nSWIFT MT54x / Euroclear",
         Inches(6.2), Inches(2.97), Inches(3.2), Inches(0.65),
         font_size=10.5, color=C_GREY, align=PP_ALIGN.CENTER)

# Types de mismatches
mm = [
    ("MISSING_BO", "Trade FO sans settlement BO\n→ CRITICAL", C_RED),
    ("MISSING_FO", "Settlement BO orphelin\n→ HIGH", C_ORANGE),
    ("PRICE",      "Ecart de prix > 5 bps\n→ MEDIUM/HIGH", RGBColor(0xff, 0xd7, 0x00)),
    ("QUANTITY",   "Ecart quantite > 0.1%\n→ CRITICAL si >1%", C_GREY),
    ("VALUE_DATE", "Ecart date de valeur\n→ MEDIUM", C_BLUE),
]
for i, (t, d, c) in enumerate(mm):
    x = Inches(0.5 + i * 2.55)
    add_rect(sl, x, Inches(4.0), Inches(2.38), Inches(2.6), C_SURFACE)
    add_rect(sl, x, Inches(4.0), Inches(2.38), Pt(3), c)
    add_text(sl, t, x + Inches(0.12), Inches(4.1),
             Inches(2.2), Inches(0.38), font_size=11, bold=True, color=c)
    add_text(sl, d, x + Inches(0.12), Inches(4.5),
             Inches(2.2), Inches(0.55), font_size=10, color=C_GREY)

# Resultats
add_rect(sl, Inches(10.0), Inches(2.55), Inches(2.9), Inches(4.05), C_SURFACE)
add_text(sl, "Resultats demo",
         Inches(10.1), Inches(2.65), Inches(2.7), Inches(0.38),
         font_size=12, bold=True, color=C_ACCENT)
res = ["53 trades FO scannes", "49 settlements BO", "8 mismatches detectes",
       "2 MISSING_BO → CRITICAL", "1 orphelin BO → HIGH", "82% match rate"]
for j, r in enumerate(res):
    add_text(sl, f"▸ {r}", Inches(10.1), Inches(3.1 + j * 0.48),
             Inches(2.7), Inches(0.42), font_size=10.5, color=C_WHITE)


# ══════════════════════════════════════════════
# SLIDE 5 — DATA INTEGRITY & CLEAN DATA
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Data Integrity — Source Unique de Verite",
              "Synchronisation proactive Affinity CRM → Notion → Back-Office en < 5 minutes")
slide_number(sl, 5, TOTAL)

# 3 sources
sources = [
    ("Affinity CRM",         "3 min",  "SYNCED", C_ACCENT, "Webhook temps reel\n52 opportunites\nStatus: PENDING/CONFIRMED"),
    ("Notion Deal Memos",    "47 min", "STALE",  C_ORANGE, "Sync horaire\n47 deal memos\nNotes IC + KYC/AML flags"),
    ("Back-Office Broadridge","12h",   "STALE",  C_RED,    "Batch nocturne\n49 settlements\nGap critique detecte"),
]
for i, (name, lag, status, col, detail) in enumerate(sources):
    x = Inches(0.5 + i * 4.3)
    add_rect(sl, x, Inches(2.6), Inches(4.0), Inches(2.4), C_SURFACE)
    add_rect(sl, x, Inches(2.6), Inches(4.0), Pt(4), col)
    add_text(sl, name, x + Inches(0.15), Inches(2.7),
             Inches(3.7), Inches(0.4), font_size=13, bold=True, color=col)
    add_text(sl, f"Lag: {lag}  ·  {status}",
             x + Inches(0.15), Inches(3.12), Inches(3.7), Inches(0.35),
             font_size=11, bold=True, color=col)
    add_text(sl, detail, x + Inches(0.15), Inches(3.5),
             Inches(3.7), Inches(0.85), font_size=10.5, color=C_GREY)

# Alerte sync gap
add_rect(sl, Inches(0.5), Inches(5.15), Inches(12.33), Inches(0.65), RGBColor(0x2a, 0x14, 0x14))
add_text(sl, "SYNC GAP CRITIQUE — Back-Office accuse 12h de retard vs Affinity CRM. "
             "Les donnees BO peuvent ne pas refleter les tickets FO recents.",
         Inches(0.7), Inches(5.22), Inches(12), Inches(0.5),
         font_size=11, color=C_RED)

# Fonctions cles
bullet_card(sl, Inches(0.5), Inches(5.95), Inches(5.8), Inches(1.35),
            "ensure_data_integrity()  [SLA < 5min]", [
    "Propage status/turnover du CRM vers BO et Notion automatiquement",
    "Journalise chaque action dans audit/sync_actions.json",
], title_color=C_ACCENT, font_size=11)

bullet_card(sl, Inches(6.55), Inches(5.95), Inches(6.3), Inches(1.35),
            "scan_notion_for_kyc_aml()  [MISSING_BO → KYC check]", [
    "Scanne les notes Notion pour detecter un blocage KYC/AML",
    "Si flag trouve : suspend le settlement + escalade MLRO",
], title_color=C_ORANGE, font_size=11)


# ══════════════════════════════════════════════
# SLIDE 6 — DETECTION FRAUDE CUMCUM (PRIORITE)
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
add_rect(sl, 0, 0, SLIDE_W, SLIDE_H, RGBColor(0x14, 0x0a, 0x12))
logo_text(sl)
divider(sl)
add_text(sl, "Detection Fraude — CumCum / CumEx",
         Inches(0.5), Inches(1.25), Inches(12), Inches(0.65),
         font_size=26, bold=True, color=C_RED)
add_text(sl, "Art. 119bis CGI  ·  DAC6 Hallmark E3 (Dir. 2018/822/UE)  ·  MAR Art. 12",
         Inches(0.5), Inches(1.95), Inches(12), Inches(0.4),
         font_size=14, color=C_PINK, italic=True)
slide_number(sl, 6, TOTAL)

# Schema du mecanisme CumCum
add_rect(sl, Inches(0.5), Inches(2.55), Inches(5.6), Inches(3.55), C_SURFACE)
add_text(sl, "Schema CumCum detecte",
         Inches(0.65), Inches(2.65), Inches(5.3), Inches(0.38),
         font_size=12, bold=True, color=C_RED)

steps = [
    ("J-5 a J-1", "Entite etrangere (LU/IE/KY) VEND les titres FR a une entite francaise", C_ORANGE),
    ("J 0",       "L'entite francaise percoit le dividende SANS retenue a la source (~30%)", C_RED),
    ("J+1 a J+5", "L'entite francaise re-VEND les titres a l'entite etrangere", C_ORANGE),
    ("RESULTAT",  "Retenue a la source evitee illegalement — partage du gain fiscal", C_RED),
]
for i, (day, desc, col) in enumerate(steps):
    add_rect(sl, Inches(0.65), Inches(3.15 + i * 0.71), Inches(0.9), Inches(0.56),
             RGBColor(0x2a, 0x14, 0x14))
    add_text(sl, day, Inches(0.65), Inches(3.2 + i * 0.71),
             Inches(0.9), Inches(0.45), font_size=9, bold=True, color=col,
             align=PP_ALIGN.CENTER)
    add_text(sl, desc, Inches(1.65), Inches(3.2 + i * 0.71),
             Inches(4.25), Inches(0.45), font_size=10.5, color=C_WHITE)

# Signaux detectes
add_rect(sl, Inches(6.35), Inches(2.55), Inches(6.5), Inches(2.0), C_SURFACE)
add_text(sl, "5 Signaux de Detection (Isolation Forest + regles metier)",
         Inches(6.5), Inches(2.65), Inches(6.2), Inches(0.38),
         font_size=12, bold=True, color=C_PINK)
signals = [
    "Volume spike z-score > 2.5 sigma sur actions francaises (ISIN FR*)",
    "Contrepartie dans pays a fiscalite favorable (LU, IE, KY, CH...)",
    "Aller-retour court terme < 10 jours, quantites quasi-identiques (+/-2%)",
    "Concentration autour de la date ex-dividende (+/-5 jours)",
    "Notionnel >= 500 000 EUR (seuil DAC6 Directive 2018/822/UE)",
]
for i, s in enumerate(signals):
    add_text(sl, f"  ● {s}", Inches(6.5), Inches(3.1 + i * 0.28),
             Inches(6.2), Inches(0.26), font_size=10, color=C_WHITE)

# Resultats demo
add_rect(sl, Inches(6.35), Inches(4.65), Inches(6.5), Inches(1.45), C_SURFACE)
add_rect(sl, Inches(6.35), Inches(4.65), Inches(6.5), Pt(3), C_RED)
add_text(sl, "Resultats sur donnees demo (23/02/2026)",
         Inches(6.5), Inches(4.75), Inches(6.2), Inches(0.38),
         font_size=12, bold=True, color=C_RED)
demo_res = [
    ("3", "patterns CumCum detectes", C_RED),
    ("2.19M EUR", "risque fiscal (retenue evitee)", C_RED),
    ("3 / 3", "patterns DAC6 reportables", C_ORANGE),
    ("1", "Rogue Trade (IF score -0.27)", C_ORANGE),
]
for i, (val, lbl, col) in enumerate(demo_res):
    col_x = 6.5 + (i % 2) * 3.2
    row_y = 5.2 + (i // 2) * 0.42
    add_text(sl, f"{val}  —  {lbl}",
             Inches(col_x), Inches(row_y), Inches(3.0), Inches(0.38),
             font_size=10.5, color=col, bold=(i < 2))

# Exemples patterns CRITICAL
add_rect(sl, Inches(0.5), Inches(6.22), Inches(12.33), Inches(0.7), RGBColor(0x2a, 0x10, 0x10))
patterns_ex = [
    "[CRITICAL] BNP Paribas · DUBLIN_EQUITY_FUND_IE (IR) · 54.3M EUR notionnel · +1 035 000 EUR retenue evitee",
    "[CRITICAL] Sanofi · CAYMAN_ALPHA_FUND_KY (KY) · 84.1M EUR notionnel · +1 037 760 EUR retenue evitee",
]
for i, p in enumerate(patterns_ex):
    add_text(sl, p, Inches(0.65), Inches(6.28 + i * 0.3),
             Inches(12.0), Inches(0.28), font_size=9.5, color=C_RED, bold=(i == 0))


# ══════════════════════════════════════════════
# SLIDE 7 — ISOLATION FOREST & ANOMALIES
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Detection d'Anomalies — Isolation Forest",
              "Risk & Forecast · Portefeuille PE · Rogue Trading · 3 detecteurs ML")
slide_number(sl, 7, TOTAL)

bullet_card(sl, Inches(0.5), Inches(2.55), Inches(5.6), Inches(4.5),
            "Isolation Forest (scikit-learn)", [
    "Algorithme non supervise pour la detection d'outliers",
    "Partitionne aleatoirement l'espace de features",
    "Anomalies isolees en moins de splits → score negatif",
    "Contamination cible : 5-30% selon le module",
    "Re-entrain. automatique si MAPE drift > 30%",
    "200 arbres, random_state=42, StandardScaler",
])

bullet_card(sl, Inches(6.45), Inches(2.55), Inches(6.4), Inches(1.9),
            "Risk & Forecast (series temporelles)", [
    "PnL : z-score > 3 sigma sur fenetre glissante 30j",
    "VaR_1d : ruptures structurelles (algorithme PELT)",
    "Volatility : clustering de regimes GARCH/ARCH",
], title_color=C_BLUE)

bullet_card(sl, Inches(6.45), Inches(4.55), Inches(6.4), Inches(1.6),
            "Portefeuille PE (KPIs startups)", [
    "Features : revenue_growth, burn_rate, runway, revenue_eur",
    "runway_months < 6 → toujours CRITICAL/HIGH",
    "Score IF < -0.15 → alerte HIGH, < -0.35 → CRITICAL",
], title_color=C_ORANGE)

bullet_card(sl, Inches(6.45), Inches(6.25), Inches(6.4), Inches(1.15),
            "Rogue Trading (trades FO)", [
    "Features : price, quantity, notional_eur, price_deviation",
    "Isolates position non autorisee / fraude interne",
], title_color=C_RED)


# ══════════════════════════════════════════════
# SLIDE 8 — PORTEFEUILLE NON-COTE
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Module Portefeuille Non-Cote (Private Equity)",
              "Monitoring KPIs startups · Time to Default · Projections CA")
slide_number(sl, 8, TOTAL)

startups = [
    ("PayEdge",      "FinTech",     "18.0 mois", "3.60x", "OK",    C_GREEN),
    ("AgriSense",    "AgriTech",    "4.0 mois",  "2.50x", "ALERTE",C_ORANGE),
    ("MedTrace",     "HealthTech",  "18.1 mois", "3.00x", "OK",    C_GREEN),
    ("CarbonLedger", "GreenTech",   "14.7 mois", "2.10x", "ATTN",  RGBColor(0xff,0xd7,0x00)),
    ("LogiChain",    "Logistique",  "2.0 mois",  "2.18x", "CRIT",  C_RED),
    ("SecureAuth",   "Cybersec.",   "18.0 mois", "3.67x", "OK",    C_GREEN),
]
headers = ["Startup", "Secteur", "Runway", "MOIC", "Statut"]
col_x = [0.5, 2.4, 4.5, 6.4, 8.0]
for j, h in enumerate(headers):
    add_text(sl, h, Inches(col_x[j]), Inches(2.58),
             Inches(1.8), Inches(0.3), font_size=11, bold=True, color=C_ACCENT)
add_rect(sl, Inches(0.5), Inches(2.9), Inches(9.1), Pt(1), C_SURFACE)
for i, (name, sec, run, moic, stat, col) in enumerate(startups):
    y_r = Inches(2.97 + i * 0.55)
    bg = RGBColor(0x18, 0x1c, 0x2e) if i % 2 == 0 else C_BG
    add_rect(sl, Inches(0.5), y_r - Inches(0.03), Inches(9.1), Inches(0.53), bg)
    for j, val in enumerate([name, sec, run, moic, stat]):
        c = col if j == 4 else (C_RED if run in ["2.0 mois", "4.0 mois"] and j == 2 else C_WHITE)
        add_text(sl, val, Inches(col_x[j]), y_r, Inches(1.8), Inches(0.48),
                 font_size=11, color=c, bold=(j == 4))

add_rect(sl, Inches(9.8), Inches(2.55), Inches(3.05), Inches(4.5), C_SURFACE)
kpis_pe = [("Capital investi", "28.5 M EUR"), ("Valorisation", "85.5 M EUR"),
            ("MOIC global", "3.00 x"), ("Runway moyen", "11.4 mois"),
            ("Anomalies crit.", "1 (LogiChain)"), ("Anomalies high", "2")]
add_text(sl, "Synthese portefeuille",
         Inches(9.95), Inches(2.65), Inches(2.8), Inches(0.4),
         font_size=12, bold=True, color=C_ACCENT)
for k, (lbl, val) in enumerate(kpis_pe):
    y_k = Inches(3.2 + k * 0.58)
    add_text(sl, lbl,  Inches(9.95), y_k, Inches(1.7), Inches(0.35),
             font_size=10.5, color=C_GREY)
    add_text(sl, val,  Inches(11.6), y_k, Inches(1.1), Inches(0.35),
             font_size=10.5, bold=True, color=C_WHITE, align=PP_ALIGN.RIGHT)


# ══════════════════════════════════════════════
# SLIDE 9 — VENTURE & RISK MONITOR
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Venture & Risk Monitor",
              "Startup Reporter · Forecast vs Objectifs Contractuels · Chat Q&A Groq LLM")
slide_number(sl, 9, TOTAL)

vrm_modules = [
    ("Startup Reporter", C_PURPLE, [
        "MRR, Burn Rate, Runway calcules automatiquement",
        "Burn Multiple annualise : Annual Burn / Annual New ARR",
        "Rule of 40 : Croissance% + Marge operationnelle%",
        "Rapport Markdown genere + telechargement .md",
        "Trigger : manuel | kpi_update | anomalie",
    ]),
    ("Forecast vs Contractuel", C_BLUE, [
        "Graphique Plotly 3 courbes : Reel / IA / Objectif contrat",
        "Badge BEAT / MISS par startup",
        "Covenants Series B, Bridge Loan Milestone",
        "Horizon 6 mois avec intervalle de confiance",
    ]),
    ("Compliance + Chat Q&A", C_ORANGE, [
        "3 compteurs : Settlement cut-off / LP Reporting / IC Date",
        "Alertes ML pilotees par Isolation Forest",
        "Chat Q&A : Groq llama-3.3-70b, contexte portefeuille injecte",
        "4 questions rapides pre-definies (MRR, risques...)",
        "Historique de conversation persistant (session_state)",
    ]),
]

for i, (title, col, pts) in enumerate(vrm_modules):
    x = Inches(0.5 + i * 4.3)
    bullet_card(sl, x, Inches(2.55), Inches(4.1), Inches(4.55),
                title, pts, title_color=col, font_size=11)


# ══════════════════════════════════════════════
# SLIDE 10 — RAPPORT STEERCO & LLM
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Rapport SteerCo — Generation par LLM",
              "Groq API · Llama 3.3 70B · Analyse narrative automatique")
slide_number(sl, 10, TOTAL)

sections_rpt = [
    ("1", "Synthese executive",   "MOIC, etat global, points de vigilance"),
    ("2", "Tableau KPIs",         "CA, croissance, burn, runway, statut"),
    ("3", "Anomalies detectees",  "Isolation Forest + commentaire IA"),
    ("4", "Projections CA",       "Trajectoires et risques de deviation"),
    ("5", "Recommandations",      "3-5 actions classees urgence x impact"),
    ("6", "Notes de reunion",     "Import simule depuis Notion"),
]
for i, (num, title, desc) in enumerate(sections_rpt):
    row = i % 3
    col_i = i // 3
    x = Inches(0.5 + col_i * 6.4)
    y = Inches(2.55 + row * 1.48)
    add_rect(sl, x, y, Inches(6.0), Inches(1.3), C_SURFACE)
    add_rect(sl, x, y, Pt(4), Inches(1.3), C_ACCENT)
    add_text(sl, f"Section {num}  ·  {title}",
             x + Inches(0.18), y + Inches(0.1), Inches(5.6), Inches(0.4),
             font_size=13, bold=True, color=C_WHITE)
    add_text(sl, desc,
             x + Inches(0.18), y + Inches(0.55), Inches(5.6), Inches(0.6),
             font_size=11.5, color=C_GREY)

add_rect(sl, Inches(0.5), Inches(7.05), Inches(12.33), Inches(0.35), C_SURFACE)
add_text(sl, "Groq llama-3.3-70b-versatile  ·  Retry 3x sur rate-limit  ·  Export Markdown + telechargement dashboard  ·  Prompt : role Senior PE Analyst CA-CIB",
         Inches(0.6), Inches(7.08), Inches(12), Inches(0.3),
         font_size=9.5, color=C_GREY, align=PP_ALIGN.CENTER)


# ══════════════════════════════════════════════
# SLIDE 11 — DASHBOARD — 4 ONGLETS
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Dashboard CIB FLOW — 4 Onglets",
              "Streamlit · Dark Corporate Theme · Temps reel · Tableaux KPI styles")
slide_number(sl, 11, TOTAL)

tabs_info = [
    ("Risk & Forecast", C_BLUE, [
        "4 KPI cards + tableau synthetique systeme",
        "Graphique historique + forecast bande IC 80%",
        "Flux alertes systeme en temps reel",
        "Tableau derniers rapports generes",
    ]),
    ("Reconciliation MO", C_ACCENT, [
        "Tableau KPI reconciliation + jauge match rate",
        "Tableau mismatches colore par severite",
        "Data Integrity Monitor (3 sources + sync gap)",
        "Proactive Sync Agent + Audit Trail JSON",
    ]),
    ("Venture & Risk", C_PURPLE, [
        "KPI strip MRR / Burn Multiple / Runway",
        "Graphique forecast vs objectifs contractuels",
        "Compliance alerts + compteurs cut-off",
        "Chat Q&A Groq LLM + rapports startup",
    ]),
    ("Fraude & Compliance", C_RED, [
        "Patterns CumCum + risque fiscal DAC6",
        "Tableau Rogue Trading (Isolation Forest)",
        "Model Drift Monitor (PSI / MAPE / KS-test)",
        "Tableau KPI fraude + recommandations reglementaires",
    ]),
]

for i, (tab_name, col, features) in enumerate(tabs_info):
    x = Inches(0.5 + i * 3.2)
    add_rect(sl, x, Inches(2.6), Inches(3.0), Inches(4.35), C_SURFACE)
    add_rect(sl, x, Inches(2.6), Inches(3.0), Pt(4), col)
    add_text(sl, tab_name, x + Inches(0.12), Inches(2.7),
             Inches(2.8), Inches(0.4), font_size=12, bold=True, color=col)
    for j, feat in enumerate(features):
        add_text(sl, f"▸ {feat}",
                 x + Inches(0.12), Inches(3.22 + j * 0.82),
                 Inches(2.8), Inches(0.75), font_size=10.5, color=C_WHITE)

add_text(sl, "CSS Dark Corporate  ·  @st.cache_data(ttl=60/120)  ·  plotly.graph_objects  ·  render_kpi_table() stylisee pandas",
         Inches(0.5), Inches(7.08), Inches(12.33), Inches(0.3),
         font_size=9, color=C_GREY, align=PP_ALIGN.CENTER)


# ══════════════════════════════════════════════
# SLIDE 12 — STACK TECHNIQUE
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Stack Technique",
              "Python 3.12 · Pydantic v2 · LangGraph · Groq · Streamlit · scikit-learn · scipy")
slide_number(sl, 12, TOTAL)

categories = [
    ("Orchestration", C_ACCENT, [
        "LangGraph StateGraph",
        "Pydantic v2 (contrats stricts)",
        "RunContext propage",
        "Audit lineage SQLAlchemy",
        "audit/sync_log.json",
    ]),
    ("Intelligence Artificielle", C_BLUE, [
        "Isolation Forest (sklearn)",
        "StandardScaler + 200 arbres",
        "statsforecast AutoETS/ARIMA",
        "scipy.stats (KS-test, PSI)",
        "Groq Llama 3.3 70B (LLM)",
    ]),
    ("Donnees & Visualisation", C_ORANGE, [
        "pandas · numpy",
        "Plotly Graph Objects",
        "Streamlit (dashboard)",
        "SQLite / PostgreSQL",
        "audit/drift_log.json",
    ]),
    ("Domaine Financier", C_PURPLE, [
        "Murex MX.3 (FO)",
        "Broadridge / SWIFT MT54x",
        "Art. 119bis CGI (CumCum)",
        "DAC6 Dir. 2018/822/UE",
        "T+2 Settlement standard",
    ]),
]

for i, (cat, col, items) in enumerate(categories):
    x = Inches(0.5 + i * 3.15)
    add_rect(sl, x, Inches(2.6), Inches(2.95), Inches(4.45), C_SURFACE)
    add_rect(sl, x, Inches(2.6), Inches(2.95), Pt(4), col)
    add_text(sl, cat, x + Inches(0.12), Inches(2.7),
             Inches(2.75), Inches(0.45), font_size=12, bold=True, color=col)
    for j, item in enumerate(items):
        add_text(sl, f"▸  {item}",
                 x + Inches(0.12), Inches(3.24 + j * 0.73),
                 Inches(2.75), Inches(0.65), font_size=11.5, color=C_WHITE)


# ══════════════════════════════════════════════
# SLIDE 13 — CONTRATS PYDANTIC
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Contrats Pydantic v2 — Data Contracts Stricts",
              "Chaque agent INPUT/OUTPUT valide — rien ne circule sans schema")
slide_number(sl, 13, TOTAL)

schemas = [
    ("RunContext",        C_ACCENT, "Contexte partage : run_id, date, perimeter, sources, triggered_by"),
    ("Trade",            C_ACCENT, "Ticket FO : instrument, ISIN, side, quantity, price, desk, trader"),
    ("Settlement",       C_ACCENT, "Reglement BO : settled_quantity, settled_price, settlement_date"),
    ("Mismatch",         C_ACCENT, "Ecart FO/BO : type, severity, fo_value, bo_value, delta_pct"),
    ("SyncAction",       C_BLUE,   "Action sync : source_from/to, auto_resolve, impact_on_rate, status"),
    ("IntegrityReport",  C_BLUE,   "Rapport integrite : sources[], proposed_actions[], gap_severity"),
    ("StartupKPI",       C_ORANGE, "KPIs PE : burn_rate, cash, runway_months, ARR, churn, valuation"),
    ("PortfolioOutput",  C_ORANGE, "Resultat PE : startups[], anomalies[], forecasts[], report_markdown"),
    ("CumCumPattern",    C_RED,    "Fraude : isin, counterparty_country, volume_zscore, dividend_avoided_eur, DAC6"),
    ("FraudAlert",       C_RED,    "Alerte : pattern_type, trade_ids, anomaly_score, regulatory_reference"),
    ("FraudReport",      C_RED,    "Rapport fraude : cumcum_patterns[], rogue_alerts[], total_tax_risk_eur"),
    ("DriftReport",      C_PINK,   "Drift : metrics[], retrain_needed[], has_critical (PSI/MAPE/KS)"),
]

col1 = schemas[:6]
col2 = schemas[6:]
for i, (name, col, desc) in enumerate(col1):
    y_r = Inches(2.6 + i * 0.77)
    add_rect(sl, Inches(0.5), y_r, Inches(6.2), Inches(0.72), C_SURFACE)
    add_text(sl, name, Inches(0.65), y_r + Inches(0.07),
             Inches(2.0), Inches(0.35), font_size=11, bold=True, color=col)
    add_text(sl, desc, Inches(2.7), y_r + Inches(0.07),
             Inches(3.85), Inches(0.6), font_size=10, color=C_GREY)

for i, (name, col, desc) in enumerate(col2):
    y_r = Inches(2.6 + i * 0.77)
    add_rect(sl, Inches(7.0), y_r, Inches(5.85), Inches(0.72), C_SURFACE)
    add_text(sl, name, Inches(7.15), y_r + Inches(0.07),
             Inches(2.0), Inches(0.35), font_size=11, bold=True, color=col)
    add_text(sl, desc, Inches(9.25), y_r + Inches(0.07),
             Inches(3.45), Inches(0.6), font_size=10, color=C_GREY)


# ══════════════════════════════════════════════
# SLIDE 14 — MODEL DRIFT MONITOR
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Model Drift Monitor",
              "Surveillance continue de la qualite des modeles de prevision")
slide_number(sl, 14, TOTAL)

drift_metrics = [
    ("MAPE Drift",    C_ORANGE, "> +15% → WARNING\n> +30% → CRITICAL\n(re-entrainement)", "Degradation de l'erreur de prevision vs baseline"),
    ("PSI",           C_RED,    "> 0.10 → WARNING\n> 0.20 → CRITICAL\n(derive distribution)", "Population Stability Index — derive des features d'entree"),
    ("Coverage 90%",  C_BLUE,   "< 80% → WARNING\n< 60% → CRITICAL\n(IC non fiable)", "% des realisations dans l'intervalle [p10, p90]"),
    ("KS-test",       C_PURPLE, "p-value < 0.05 → WARN\np-value < 0.025 → CRIT\n(distributions diff.)", "Test Kolmogorov-Smirnov : similarite distributions"),
]

for i, (name, col, thresholds, desc) in enumerate(drift_metrics):
    x = Inches(0.5 + i * 3.2)
    add_rect(sl, x, Inches(2.6), Inches(3.0), Inches(3.5), C_SURFACE)
    add_rect(sl, x, Inches(2.6), Inches(3.0), Pt(4), col)
    add_text(sl, name, x + Inches(0.12), Inches(2.7),
             Inches(2.8), Inches(0.4), font_size=13, bold=True, color=col)
    add_text(sl, thresholds,
             x + Inches(0.12), Inches(3.18), Inches(2.8), Inches(0.9),
             font_size=11, color=C_WHITE)
    add_text(sl, desc,
             x + Inches(0.12), Inches(4.15), Inches(2.8), Inches(0.8),
             font_size=10, color=C_GREY, italic=True)

bullet_card(sl, Inches(0.5), Inches(6.2), Inches(12.33), Inches(1.1),
            "Fonctionnement — ModelDriftMonitor.run()", [
    "Surveille 3 series (PnL, VaR_1d, Volatility)  ·  Journalise dans audit/drift_log.json  ·  retrain_needed[] si MAPE ou PSI critique",
    "En prod : connecter aux vraies metriques ForecastingAgent  ·  Declencher MLflow retraining pipeline",
], title_color=C_ACCENT, font_size=11)


# ══════════════════════════════════════════════
# SLIDE 15 — RESULTATS & KPIs
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
logo_text(sl)
divider(sl)
section_title(sl, "Resultats — Ce que CIB FLOW detecte",
              "Demo sur donnees simulees realistes CA-CIB · 23 Fevrier 2026")
slide_number(sl, 15, TOTAL)

results_blocks = [
    ("Reconciliation MO", C_BLUE, [
        ("53",   "tickets FO scannes (EQUITY/RATES/FX)"),
        ("8",    "mismatches detectes automatiquement"),
        ("2",    "MISSING_BO → CRITICAL (trade non regle)"),
        ("82%",  "match rate → alerte < 95% seuil"),
    ]),
    ("Fraude & Compliance", C_RED, [
        ("3",      "patterns CumCum detectes"),
        ("2.19 M EUR", "retenue a source evitee"),
        ("3",      "patterns DAC6 Hallmark E3 requis"),
        ("1",      "Rogue Trade IF (score -0.27)"),
    ]),
    ("Portefeuille PE", C_ORANGE, [
        ("6",      "startups surveillees"),
        ("3.00x",  "MOIC global portefeuille"),
        ("2",      "startups en danger (< 6 mois runway)"),
        ("3",      "anomalies Isolation Forest detectees"),
    ]),
    ("IA & Systeme", C_ACCENT, [
        ("5",     "sections rapport SteerCo (Groq)"),
        ("< 30s", "generation rapport complet"),
        ("4",     "metriques drift surveillees / serie"),
        ("15+",   "agents orchestres par LangGraph"),
    ]),
]

for i, (title, col, kpis) in enumerate(results_blocks):
    x = Inches(0.5 + i * 3.2)
    add_rect(sl, x, Inches(2.6), Inches(3.0), Inches(4.45), C_SURFACE)
    add_rect(sl, x, Inches(2.6), Pt(4), Inches(4.45), col)
    add_text(sl, title, x + Inches(0.14), Inches(2.7),
             Inches(2.8), Inches(0.38), font_size=12, bold=True, color=col)
    for j, (val, lbl) in enumerate(kpis):
        y_kpi = Inches(3.2 + j * 0.88)
        add_rect(sl, x + Inches(0.14), y_kpi, Inches(2.72), Inches(0.78),
                 RGBColor(0x14, 0x18, 0x28))
        add_text(sl, val, x + Inches(0.22), y_kpi + Inches(0.04),
                 Inches(1.35), Inches(0.42), font_size=20, bold=True, color=col)
        add_text(sl, lbl, x + Inches(1.55), y_kpi + Inches(0.18),
                 Inches(1.2), Inches(0.4), font_size=9.5, color=C_GREY)


# ══════════════════════════════════════════════
# SLIDE 16 — PERSPECTIVES & CONCLUSION
# ══════════════════════════════════════════════
sl = blank_slide(prs)
fill_bg(sl)
add_rect(sl, 0, 0, SLIDE_W, SLIDE_H, RGBColor(0x0d, 0x11, 0x1e))
add_rect(sl, 0, 0, Inches(0.08), SLIDE_H, C_ACCENT)

add_text(sl, "Perspectives & Conclusion",
         Inches(0.6), Inches(0.9), Inches(10), Inches(0.7),
         font_size=30, bold=True, color=C_WHITE)
add_rect(sl, Inches(0.6), Inches(1.65), Inches(3.5), Pt(2), C_ACCENT)
add_text(sl, "CIB FLOW v2.0 — Pret pour une mise en production progressive  ·  15 agents  ·  4 onglets  ·  Conformite DAC6",
         Inches(0.6), Inches(1.8), Inches(12), Inches(0.4),
         font_size=13, color=C_GREY, italic=True)
slide_number(sl, 16, TOTAL)

evolutions = [
    ("Court terme", C_BLUE, [
        "Connexion APIs reelles (Murex, Broadridge, Euronext dividendes)",
        "Reporting DAC6 automatique vers DGFiP (TDFC/EDIFIA)",
        "Alerting Teams + email + tickets Jira automatiques",
        "MLflow pour versionning et retraining automatique",
    ]),
    ("Moyen terme", C_ACCENT, [
        "LangGraph multi-etapes avec boucles d'approbation MLRO",
        "Fine-tuning LLM sur jurisprudence fiscale CumCum FR",
        "Integration screening AML/PEP temps reel (Refinitiv)",
        "Dashboard temps reel (WebSocket) + push alerts mobile",
    ]),
    ("Long terme", C_ORANGE, [
        "Agent autonome ReAct pour resolution mismatches",
        "Expansion : CSRD, stress-testing FRTB, IRRBB",
        "Federation multi-banques (hors CA-CIB) via API securisee",
        "Deploiement cloud Azure Private Link / HSM (MPC keys)",
    ]),
]

for i, (phase, col, items) in enumerate(evolutions):
    x = Inches(0.5 + i * 4.3)
    add_rect(sl, x, Inches(2.55), Inches(4.05), Inches(4.55), C_SURFACE)
    add_rect(sl, x, Inches(2.55), Inches(4.05), Pt(4), col)
    add_text(sl, phase, x + Inches(0.15), Inches(2.65),
             Inches(3.8), Inches(0.4), font_size=13, bold=True, color=col)
    for j, item in enumerate(items):
        add_text(sl, f"▸  {item}",
                 x + Inches(0.15), Inches(3.15 + j * 0.85),
                 Inches(3.8), Inches(0.78), font_size=10.5, color=C_WHITE)

add_rect(sl, Inches(0.5), Inches(7.1), Inches(12.33), Pt(1), C_ACCENT)
add_text(sl,
         "CIB FLOW v2.0  ·  15 Agents  ·  Python 3.12  ·  LangGraph  ·  Groq Llama-3.3-70B  ·  scikit-learn  ·  Streamlit  ·  CA-CIB",
         Inches(0.5), Inches(7.15), Inches(12.33), Inches(0.3),
         font_size=9.5, color=C_GREY, align=PP_ALIGN.CENTER)


# ─────────────────────────────────────────────
# Sauvegarde
# ─────────────────────────────────────────────
import os
OUTPUT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "CIB FLOW_Presentation.pptx"
)
prs.save(OUTPUT)
print(f"Presentation generee : {OUTPUT}  ({TOTAL} slides)")
