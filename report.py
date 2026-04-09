"""Posture Health Report – PDF generator.

Creates a branded, professional PDF summarising a user's posture analysis
history.  Includes AI-powered personalised insights when available.
Designed to be called from the Streamlit app and returned as
downloadable bytes.
"""

from __future__ import annotations

import io
import os
import tempfile
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")  # headless backend – no GUI window
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from fpdf import FPDF


# ── Colour palette (matches the Streamlit app) ──────────────────────────
BRAND      = (15, 76, 129)     # #0f4c81
BRAND_LIGHT = (220, 236, 255)  # #dcecff
TEXT_DARK   = (15, 23, 42)     # #0f172a
TEXT_MUTED  = (71, 85, 105)    # #475569
GOOD        = (21, 128, 61)    # #15803d
GOOD_BG     = (220, 252, 231)  # #dcfce7
WARN        = (180, 83, 9)     # #b45309
WARN_BG     = (254, 243, 199)  # #fef3c7
BAD         = (185, 28, 28)    # #b91c1c
BAD_BG      = (254, 226, 226)  # #fee2e2
WHITE       = (255, 255, 255)
LIGHT_BG    = (242, 245, 249)  # #f2f5f9
LINE_COLOR  = (219, 227, 239)  # #dbe3ef


def _score_style(score: int):
    """Return (label, foreground RGB, background RGB) for a score."""
    if score >= 80:
        return "Excellent", GOOD, GOOD_BG
    if score >= 50:
        return "Moderate", WARN, WARN_BG
    return "Needs Attention", BAD, BAD_BG


def _grade(score: int) -> str:
    if score >= 90:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def _build_trend_chart(scores: List[int]) -> str:
    """Render the score-trend chart with matplotlib and return a temp PNG path."""
    ordered = list(reversed(scores))
    sessions = list(range(1, len(ordered) + 1))

    fig, ax = plt.subplots(figsize=(7.2, 2.8), dpi=150)

    # Zone bands
    ax.axhspan(0, 50, color="#fee2e2", alpha=0.25)
    ax.axhspan(50, 80, color="#fef3c7", alpha=0.25)
    ax.axhspan(80, 100, color="#dcfce7", alpha=0.25)

    # Threshold lines
    ax.axhline(50, color="#b45309", linewidth=0.8, linestyle="--", alpha=0.5)
    ax.axhline(80, color="#15803d", linewidth=0.8, linestyle="--", alpha=0.5)

    # Main line + fill
    ax.plot(sessions, ordered, color="#0f4c81", linewidth=2.2, marker="o",
            markersize=5, markerfacecolor="#0f4c81", markeredgecolor="white",
            markeredgewidth=1.5, zorder=5)
    ax.fill_between(sessions, ordered, alpha=0.10, color="#0f4c81")

    # Axes
    ax.set_xlim(0.5, len(sessions) + 0.5)
    ax.set_ylim(0, 105)
    ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.set_xlabel("Session", fontsize=9, color="#475569", fontfamily="sans-serif")
    ax.set_ylabel("Score", fontsize=9, color="#475569", fontfamily="sans-serif")
    ax.tick_params(labelsize=8, colors="#475569")
    ax.set_facecolor("#fafbfd")
    ax.grid(axis="y", color="#dbe3ef", linewidth=0.5, alpha=0.7)
    for spine in ax.spines.values():
        spine.set_visible(False)

    # Zone labels
    ax.text(len(sessions) + 0.3, 82, "Excellent", fontsize=7, color="#15803d",
            ha="right", va="bottom", fontstyle="italic")
    ax.text(len(sessions) + 0.3, 52, "Moderate", fontsize=7, color="#b45309",
            ha="right", va="bottom", fontstyle="italic")

    fig.tight_layout(pad=0.6)

    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    fig.savefig(tmp.name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return tmp.name


class PostureReport(FPDF):
    """Custom FPDF subclass with branded header / footer."""

    _report_title = "Posture Health Report"
    _username = ""
    _generated_at = ""

    # ── Header ───────────────────────────────────────────────────────────
    def header(self):
        # Blue gradient-style bar
        self.set_fill_color(*BRAND)
        self.rect(0, 0, 210, 28, "F")
        # Lighter accent stripe
        self.set_fill_color(31, 111, 170)
        self.rect(0, 25, 210, 3, "F")

        self.set_y(6)
        self.set_font("Helvetica", "B", 16)
        self.set_text_color(*WHITE)
        self.cell(0, 8, self._report_title, align="L")

        self.set_font("Helvetica", "", 9)
        self.set_text_color(220, 236, 255)
        self.cell(0, 8, f"Generated {self._generated_at}", align="R")
        self.ln(14)

    # ── Footer ───────────────────────────────────────────────────────────
    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(*TEXT_MUTED)
        self.cell(0, 8, f"Posture Detection Platform  •  {self._username}  •  Page {self.page_no()}/{{nb}}", align="C")

    # ── Utility helpers ──────────────────────────────────────────────────
    def _section_title(self, title: str):
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*BRAND)
        self.cell(0, 9, title, new_x="LMARGIN", new_y="NEXT")
        # Accent underline
        self.set_draw_color(*BRAND)
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y(), self.l_margin + 40, self.get_y())
        self.ln(4)

    def _ai_insight_block(self, icon: str, heading: str, body: str):
        """Render a single AI insight sub-section as a styled card."""
        if not body or not body.strip():
            return
        if self.get_y() > 240:
            self.add_page()

        y_start = self.get_y()
        # Card background
        self.set_fill_color(248, 250, 253)
        self.set_draw_color(*LINE_COLOR)
        self.set_line_width(0.3)

        # We need to calculate card height first
        # Heading height
        heading_h = 6
        # Body height (estimate based on content)
        body_w = 170
        self.set_font("Helvetica", "", 8.5)
        # Count lines needed for body text
        body_lines = self.multi_cell(body_w, 4, body, split_only=True)
        body_h = len(body_lines) * 4 + 2
        card_h = heading_h + body_h + 6

        # Check if card fits on page
        if self.get_y() + card_h > 275:
            self.add_page()
            y_start = self.get_y()

        # Draw card
        self.roundrect(self.l_margin, y_start, 180, card_h, 3, "DF")

        # Brand accent bar on left
        self.set_fill_color(*BRAND)
        self.rect(self.l_margin, y_start, 3, card_h, "F")

        # Heading
        self.set_xy(self.l_margin + 6, y_start + 2)
        self.set_font("Helvetica", "B", 9.5)
        self.set_text_color(*BRAND)
        self.cell(0, heading_h, f"{icon}  {heading}", new_x="LMARGIN", new_y="NEXT")

        # Body text
        self.set_x(self.l_margin + 6)
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(*TEXT_DARK)
        self.multi_cell(body_w, 4, body, new_x="LMARGIN", new_y="NEXT")

        self.set_y(y_start + card_h + 3)

    def _key_value(self, key: str, value: str, bold_value: bool = True):
        self.set_font("Helvetica", "", 9.5)
        self.set_text_color(*TEXT_MUTED)
        self.cell(42, 6, key)
        self.set_font("Helvetica", "B" if bold_value else "", 9.5)
        self.set_text_color(*TEXT_DARK)
        self.cell(0, 6, value, new_x="LMARGIN", new_y="NEXT")


def generate_report(
    username: str,
    latest_score: Optional[int],
    avg_score: Optional[float],
    total_sessions: int,
    trend_slope: Optional[float],
    improvement_pct: Optional[float],
    scores: List[int],
    issues: List[str],
    exercises: Dict[str, List[Tuple[str, str, str]]],
    history_rows: List[Tuple[int, str]],
    ai_insights: Optional[Dict[str, str]] = None,
) -> bytes:
    """Build the PDF and return it as raw bytes suitable for st.download_button."""

    now = datetime.now()
    pdf = PostureReport(orientation="P", unit="mm", format="A4")
    pdf._username = username
    pdf._generated_at = now.strftime("%d %b %Y, %I:%M %p")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # ── 1. User & Summary Card ───────────────────────────────────────────
    y_start = pdf.get_y() + 2

    # Card background
    pdf.set_fill_color(*LIGHT_BG)
    pdf.roundrect(pdf.l_margin, y_start, 190 - pdf.l_margin, 36, 4, "F")

    pdf.set_xy(pdf.l_margin + 4, y_start + 3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*TEXT_DARK)
    pdf.cell(0, 6, f"Patient / User: {username}", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(pdf.l_margin + 4)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*TEXT_MUTED)
    pdf.cell(0, 5, f"Report Date: {now.strftime('%A, %d %B %Y')}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(pdf.l_margin + 4, 5, "")
    pdf.cell(0, 5, f"Total Analysis Sessions: {total_sessions}", new_x="LMARGIN", new_y="NEXT")

    pdf.set_y(y_start + 38)

    # ── 2. Score Overview ────────────────────────────────────────────────
    pdf._section_title("Score Overview")

    if latest_score is not None:
        label, fg, bg = _score_style(latest_score)
        grade = _grade(latest_score)

        # Score badge
        badge_x = pdf.l_margin
        badge_y = pdf.get_y()
        pdf.set_fill_color(*bg)
        pdf.set_draw_color(*fg)
        pdf.set_line_width(0.5)
        pdf.roundrect(badge_x, badge_y, 52, 28, 4, "DF")

        pdf.set_xy(badge_x + 2, badge_y + 2)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(*TEXT_MUTED)
        pdf.cell(48, 4, "LATEST POSTURE SCORE", align="C")

        pdf.set_xy(badge_x + 2, badge_y + 7)
        pdf.set_font("Helvetica", "B", 20)
        pdf.set_text_color(*fg)
        pdf.cell(48, 12, f"{latest_score} / 100", align="C")

        pdf.set_xy(badge_x + 2, badge_y + 20)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(*fg)
        pdf.cell(48, 5, f"{label}  ({grade})", align="C")

        # Stats column
        stats_x = badge_x + 58
        pdf.set_xy(stats_x, badge_y + 2)
        pdf._key_value("Average Score", f"{avg_score}" if avg_score is not None else "—")
        pdf.set_x(stats_x)
        pdf._key_value("Total Sessions", str(total_sessions))
        pdf.set_x(stats_x)
        pdf._key_value("Trend Slope", f"{trend_slope:+.2f} per session" if trend_slope is not None else "—")
        pdf.set_x(stats_x)
        pdf._key_value("Improvement", f"{improvement_pct:+.1f}% vs first session" if improvement_pct is not None else "—")

        pdf.set_y(badge_y + 32)
    else:
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(*TEXT_MUTED)
        pdf.cell(0, 8, "No analysis data available yet.", new_x="LMARGIN", new_y="NEXT")

    # ── AI-Powered Analysis ──────────────────────────────────────────
    if ai_insights and "error" not in ai_insights:
        pdf._section_title("AI-Powered Posture Analysis")

        # Small "Powered by" note
        pdf.set_font("Helvetica", "I", 7.5)
        pdf.set_text_color(*TEXT_MUTED)
        pdf.cell(0, 4, "Personalised insights generated by Google Gemini AI based on your performance data.",
                 new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

        insight_sections = [
            ("\u2764",  "Overall Assessment",          ai_insights.get("Overall Assessment", "")),
            ("\u2191",  "Progress Analysis",           ai_insights.get("Progress Analysis", "")),
            ("\u26a0",  "Key Concerns",                ai_insights.get("Key Concerns", "")),
            ("\u2713",  "Personalized Recommendations", ai_insights.get("Personalized Recommendations", "")),
            ("\u2605",  "Motivation & Outlook",         ai_insights.get("Motivation & Outlook", "")),
        ]

        for icon, heading, body in insight_sections:
            pdf._ai_insight_block(icon, heading, body)

        pdf.ln(2)

    # ── 3. Score Trend Chart ─────────────────────────────────────────────
    if len(scores) >= 2:
        pdf._section_title("Score Trend")
        chart_path = _build_trend_chart(scores)
        try:
            pdf.image(chart_path, x=pdf.l_margin, w=180)
        finally:
            try:
                os.unlink(chart_path)
            except OSError:
                pass
        pdf.ln(4)

    # ── 4. Detected Issues ───────────────────────────────────────────────
    if issues:
        pdf._section_title("Detected Posture Issues")
        pill_x = pdf.l_margin
        for issue in issues:
            tw = pdf.get_string_width(issue) + 10
            if pill_x + tw > 200:
                pdf.ln(9)
                pill_x = pdf.l_margin

            pdf.set_fill_color(*BAD_BG)
            pdf.set_draw_color(254, 202, 202)
            pdf.set_line_width(0.3)
            pdf.roundrect(pill_x, pdf.get_y(), tw, 7, 3, "DF")
            pdf.set_xy(pill_x + 1, pdf.get_y() + 0.5)
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(*BAD)
            pdf.cell(tw - 2, 6, issue)
            pill_x += tw + 3

        pdf.ln(12)

    # ── 5. Recommended Exercises ─────────────────────────────────────────
    if exercises:
        pdf._section_title("Recommended Exercises")

        for issue_name, exs in exercises.items():
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*BRAND)
            pdf.cell(0, 6, f"For: {issue_name}", new_x="LMARGIN", new_y="NEXT")

            for name, description, _gif in exs:
                # Check if we need a new page
                if pdf.get_y() > 255:
                    pdf.add_page()

                row_y = pdf.get_y()
                pdf.set_fill_color(*WHITE)
                pdf.set_draw_color(*LINE_COLOR)
                pdf.set_line_width(0.3)
                pdf.roundrect(pdf.l_margin, row_y, 180, 14, 3, "DF")

                pdf.set_xy(pdf.l_margin + 3, row_y + 1)
                pdf.set_font("Helvetica", "B", 9)
                pdf.set_text_color(*TEXT_DARK)
                pdf.cell(0, 5, name, new_x="LMARGIN", new_y="NEXT")

                pdf.set_x(pdf.l_margin + 3)
                pdf.set_font("Helvetica", "", 7.5)
                pdf.set_text_color(*TEXT_MUTED)
                pdf.multi_cell(174, 3.5, description, new_x="LMARGIN", new_y="NEXT")

                pdf.set_y(max(pdf.get_y(), row_y + 15))

            pdf.ln(3)

    # ── 6. Session History Table ─────────────────────────────────────────
    recent = history_rows[:15]
    if recent:
        if pdf.get_y() > 220:
            pdf.add_page()

        pdf._section_title("Recent Session History")

        # Table header
        pdf.set_fill_color(*BRAND)
        pdf.set_text_color(*WHITE)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_draw_color(*BRAND)
        pdf.cell(15, 7, "#", border=1, fill=True, align="C")
        pdf.cell(80, 7, "Date & Time", border=1, fill=True, align="C")
        pdf.cell(30, 7, "Score", border=1, fill=True, align="C")
        pdf.cell(30, 7, "Grade", border=1, fill=True, align="C")
        pdf.cell(25, 7, "Status", border=1, fill=True, align="C", new_x="LMARGIN", new_y="NEXT")

        # Table rows
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_draw_color(*LINE_COLOR)
        for idx, (score, date_str) in enumerate(recent, 1):
            label, fg, _ = _score_style(score)
            is_alt = idx % 2 == 0
            if is_alt:
                pdf.set_fill_color(248, 250, 253)
            else:
                pdf.set_fill_color(*WHITE)

            pdf.set_text_color(*TEXT_DARK)
            pdf.cell(15, 6.5, str(idx), border="LRB", fill=True, align="C")
            pdf.cell(80, 6.5, str(date_str or "—"), border="LRB", fill=True, align="C")

            pdf.set_text_color(*fg)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(30, 6.5, str(score), border="LRB", fill=True, align="C")
            pdf.cell(30, 6.5, _grade(score), border="LRB", fill=True, align="C")

            pdf.set_font("Helvetica", "", 8)
            pdf.cell(25, 6.5, label, border="LRB", fill=True, align="C", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8.5)

        pdf.ln(4)

    # ── 7. Disclaimer Footer ─────────────────────────────────────────────
    if pdf.get_y() > 250:
        pdf.add_page()
    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.set_text_color(*TEXT_MUTED)
    pdf.multi_cell(
        0, 3.5,
        "Disclaimer: This report is generated by an automated posture analysis tool using "
        "MediaPipe pose estimation. It is intended for informational purposes only and does not "
        "constitute medical advice. Consult a healthcare professional for clinical evaluation.",
        align="C",
    )

    return pdf.output()
