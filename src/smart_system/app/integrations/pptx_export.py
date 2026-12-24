"""Export a lecture deck (title / subtitle / slides[title, bullets, notes]) to .pptx bytes."""

from __future__ import annotations

import io
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

FONT_NAME = "Microsoft YaHei"
TITLE_COLOR = RGBColor(0x15, 0x4F, 0x3A)
INK_COLOR = RGBColor(0x1E, 0x2A, 0x24)
SOFT_COLOR = RGBColor(0x51, 0x61, 0x58)


def _set_font(run: Any, *, size: float | None = None, bold: bool | None = None, color: RGBColor | None = None) -> None:
    font = run.font
    if size is not None:
        font.size = Pt(size)
    font.bold = bold
    if color is not None:
        font.color.rgb = color
    font.name = FONT_NAME
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        element = rpr.find(qn(tag))
        if element is None:
            element = rpr.makeelement(qn(tag), {})
            rpr.append(element)
        element.set("typeface", FONT_NAME)


def build_lecture_pptx(deck: dict[str, Any]) -> bytes:
    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)

    title_layout = presentation.slide_layouts[0]
    cover = presentation.slides.add_slide(title_layout)
    title_shape = cover.shapes.title
    title_shape.left, title_shape.top = Inches(0.8), Inches(2.2)
    title_shape.width, title_shape.height = Inches(11.7), Inches(1.4)
    title_shape.text = str(deck.get("title") or "课堂讲稿")
    for paragraph in title_shape.text_frame.paragraphs:
        for run in paragraph.runs:
            _set_font(run, size=36, bold=True, color=TITLE_COLOR)
    subtitle_shape = cover.placeholders[1]
    subtitle_shape.left, subtitle_shape.top = Inches(0.9), Inches(3.8)
    subtitle_shape.width, subtitle_shape.height = Inches(11.5), Inches(1.0)
    subtitle_shape.text = str(deck.get("subtitle") or "")
    for paragraph in subtitle_shape.text_frame.paragraphs:
        for run in paragraph.runs:
            _set_font(run, size=20, bold=False, color=SOFT_COLOR)

    content_layout = presentation.slide_layouts[1]
    for slide_data in deck.get("slides") or []:
        slide = presentation.slides.add_slide(content_layout)
        heading = slide.shapes.title
        heading.left, heading.top = Inches(0.6), Inches(0.35)
        heading.width, heading.height = Inches(12.1), Inches(1.0)
        heading.text = str(slide_data.get("title") or "")
        for paragraph in heading.text_frame.paragraphs:
            for run in paragraph.runs:
                _set_font(run, size=30, bold=True, color=TITLE_COLOR)
        body = slide.placeholders[1]
        body.left, body.top = Inches(0.75), Inches(1.55)
        body.width, body.height = Inches(11.8), Inches(5.0)
        text_frame = body.text_frame
        text_frame.word_wrap = True
        text_frame.clear()
        bullets = list(slide_data.get("bullets") or [])
        if not bullets:
            bullets = [str(slide_data.get("notes") or "")[:60] or "（本页无要点）"]
        for index, bullet in enumerate(bullets):
            paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
            paragraph.text = f"• {bullet}"
            paragraph.space_after = Pt(10)
            for run in paragraph.runs:
                _set_font(run, size=20, bold=False, color=INK_COLOR)
        notes = str(slide_data.get("notes") or "").strip()
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    buffer = io.BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


__all__ = ["build_lecture_pptx"]
