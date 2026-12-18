"""Excel workbook of leads, made to be downloaded from the dashboard and uploaded to Claude.

Sheets:
  1. "Qualified leads": active leads at or above QUALIFIED_SCORE, best first, ready to work.
  2. "All leads": everything in the current dashboard filter.
  3. "Read me": what the columns mean and a ready-made prompt for Claude.
"""
from __future__ import annotations

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import config

# (field, header, width)
COLUMNS = [
    ("id", "Lead ID", 8),
    ("company", "Company", 34),
    ("sector", "Type of practice", 24),
    ("town", "Town", 16),
    ("province", "Province", 14),
    ("contact_name", "Contact person", 22),
    ("contact_role", "Role", 16),
    ("email", "Email", 30),
    ("phone", "Phone", 16),
    ("website", "Website", 30),
    ("rating", "Google rating", 9),
    ("review_count", "Reviews", 9),
    ("size_band", "Size", 10),
    ("icp_score", "Score", 8),
    ("reasons", "Why flagged", 46),
    ("status", "Status", 12),
    ("notes", "Notes", 30),
    ("created_at", "First found", 12),
    ("email_subject", "Email subject", 34),
    ("email_body", "Email draft", 70),
]

NAVY, CREAM = "071739", "F6F1EA"
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
WRAP_TOP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")

PROMPT = (
    "Attached is my Seamwise lead list. Work from the 'Qualified leads' sheet. For each lead with an "
    "email address, write a short cold email in my voice: no em dashes, no 'hope you're well', name "
    "their specific problem from 'Why flagged', explain how Seamwise fixes it, end with one ask for a "
    "short call, and keep the opt-out line. Use the 'Email draft' column as a starting point. Put the "
    "drafts in my Gmail as drafts and do not send anything until I say so. List the leads with no email "
    "separately, with their phone numbers, so I can call them."
)


def _clean(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    return ILLEGAL_CHARACTERS_RE.sub("", str(value))


def _write_sheet(ws, rows: list[dict]) -> None:
    ws.append([h for _, h, _ in COLUMNS])
    for cell in ws[1]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for i, (_, _, width) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for r, row in enumerate(rows, start=2):
        for c, (field, _, _) in enumerate(COLUMNS, start=1):
            cell = ws.cell(row=r, column=c, value=_clean(row.get(field)))
            if cell.data_type == "f":  # text like "=HYPERLINK(...)" must stay text, never a formula
                cell.data_type = "s"
            cell.alignment = WRAP_TOP if field in ("reasons", "email_body", "notes") else TOP
    ws.freeze_panes = "C2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(rows) + 1}"


def _read_me(ws, qualified: int, total: int) -> None:
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 100
    lines = [
        ("Seamwise Lead Engine", ""),
        ("Downloaded", datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Qualified leads", f"{qualified} (score {config.QUALIFIED_SCORE} or more)"),
        ("All leads in this file", str(total)),
        ("", ""),
        ("Prompt for Claude", PROMPT),
        ("", ""),
        ("Score", "0 to 100. How well the firm fits: no website, a broken or outdated site, a low Google "
                  "rating, small size, and whether there's a way to contact them."),
        ("Why flagged", "The reasons behind the score. Use these as the problem to name in outreach."),
        ("Status", "new, contacted, replied, meeting, won or lost. Change it in the dashboard after you "
                   "contact a firm, so it isn't emailed twice."),
        ("Email draft", "A first draft from the engine. Check it before sending."),
        ("POPIA", "One email per firm, keep the opt-out line, and add anyone who says no to the "
                  "Do not contact list in the dashboard. Firms on that list are never in this file."),
    ]
    for label, text in lines:
        ws.append([label, text])
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    for row in ws.iter_rows(min_row=2):
        row[0].font = Font(bold=True)
        row[0].alignment = TOP
        row[1].alignment = WRAP_TOP
    ws["B6"].fill = PatternFill("solid", fgColor=CREAM)


def build(all_rows: list[dict]) -> bytes:
    """all_rows: lead dicts with the COLUMNS fields filled in (reasons already joined as text)."""
    qualified = [r for r in all_rows
                 if (r.get("icp_score") or 0) >= config.QUALIFIED_SCORE
                 and r.get("status") not in ("excluded", "do_not_contact", "lost", "won")]
    qualified.sort(key=lambda r: -(r.get("icp_score") or 0))
    wb = Workbook()
    ws = wb.active
    ws.title = "Qualified leads"
    _write_sheet(ws, qualified)
    _write_sheet(wb.create_sheet("All leads"), all_rows)
    _read_me(wb.create_sheet("Read me"), len(qualified), len(all_rows))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
