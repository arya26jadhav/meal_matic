"""PDF report of a school's geotagged washroom photos (reportlab, imported lazily)."""
import io
import os
from datetime import datetime

from PIL import Image, ImageOps

from washroom_core import AREAS, MAX_DISTANCE_M, MAX_AGE_DAYS, flags_for, summarize


def _thumb(path: str, max_px: int = 360):
    """JPEG thumbnail bytes for the PDF, or None if the file is missing/unreadable."""
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((max_px, max_px))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=80)
            buf.seek(0)
            return buf, im.size
    except Exception:
        return None


def build_report(school, photos, location_text: str = "") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, KeepTogether
    from xml.sax.saxutils import escape

    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8.5, leading=11)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], spaceBefore=12, spaceAfter=6)
    green = colors.HexColor("#0f5c43")

    summary = summarize(photos)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Washroom Photo Report - {school.school_name}")
    story = [
        Paragraph("Washroom Photo Report", styles["Title"]),
        Paragraph(f"Generated {datetime.now().strftime('%d %b %Y, %I:%M %p')}", small),
        Spacer(1, 8),
    ]

    info = [
        ["School", escape(school.school_name or "")],
        ["UDISE code", escape(school.udise_code or "—")],
        ["Location", escape(location_text or school.location or "—")],
        ["School coordinates",
         f"{float(school.latitude):.6f}, {float(school.longitude):.6f}" if school.latitude is not None and school.longitude is not None else "Not set in school profile"],
    ]
    t = Table([[Paragraph(f"<b>{a}</b>", small), Paragraph(b, small)] for a, b in info], colWidths=[40 * mm, 134 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d3e0d9")),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f8f4")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [t, Paragraph("Summary", h2)]

    status = "Complete" if summary["complete"] else "Incomplete - missing: " + ", ".join(summary["missing"])
    story.append(Paragraph(
        f"<b>{summary['total']}</b> geotagged photo(s) &nbsp;|&nbsp; required areas covered: "
        f"<b>{summary['requiredCovered']} of {summary['requiredTotal']}</b> &nbsp;|&nbsp; "
        f"photos with flags: <b>{summary['flagged']}</b><br/>Status: <b>{escape(status)}</b>", styles["BodyText"]))
    story.append(Spacer(1, 6))

    rows = [["Area", "Required", "Photos"]] + [
        [a["label"], "Yes" if a["required"] else "No", str(a["count"])] for a in summary["areas"]
    ]
    t = Table(rows, colWidths=[90 * mm, 40 * mm, 44 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), green), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d3e0d9")),
                           ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    story += [t, Paragraph("Photos", h2)]

    if not photos:
        story.append(Paragraph("No photos have been uploaded yet.", styles["BodyText"]))

    for p in sorted(photos, key=lambda x: (list(AREAS).index(x.area) if x.area in AREAS else 99, x.uploaded_at)):
        lat, lon = float(p.latitude), float(p.longitude)
        flags = flags_for(p)
        lines = [
            f"<b>{escape(AREAS.get(p.area, (p.area,))[0])}</b>",
            f"GPS: {lat:.6f}, {lon:.6f}",
            f"Taken: {p.taken_at.strftime('%d %b %Y, %I:%M %p') if p.taken_at else 'not recorded in photo'}",
            f"Distance from school: {int(p.distance_m)} m" if p.distance_m is not None else "Distance from school: n/a",
            f"Uploaded: {p.uploaded_at.strftime('%d %b %Y, %I:%M %p')}",
        ]
        if p.note:
            lines.append(f"Note: {escape(p.note)}")
        lines.append(("<font color='#c23b3b'><b>Flags:</b> " + escape("; ".join(flags)) + "</font>") if flags
                     else "<font color='#1c7a4f'>No flags</font>")
        text = Paragraph("<br/>".join(lines), small)

        th = _thumb(p.stored_path)
        if th:
            buf_img, (w, h) = th
            iw = 62 * mm
            img = RLImage(buf_img, width=iw, height=iw * h / w)
        else:
            img = Paragraph("(image file not available)", small)
        row = Table([[img, text]], colWidths=[66 * mm, 108 * mm])
        row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                 ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#d3e0d9")),
                                 ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story += [KeepTogether([row]), Spacer(1, 6)]

    story.append(Spacer(1, 8))
    story.append(Paragraph(
        f"Only photos carrying a GPS location were accepted. Location and capture time are read from the photo's "
        f"embedded metadata (EXIF), which can be edited with special software, so treat them as supporting evidence "
        f"rather than proof. Photos are flagged if taken more than {int(MAX_DISTANCE_M)} m from the school's saved "
        f"location or more than {MAX_AGE_DAYS} days before upload.", small))
    doc.build(story)
    return buf.getvalue()
