"""Build the CSV and PDF bytes for a finished click report."""

import csv
import io
from collections import defaultdict


def build_csv(rows):
    """Return a plain CSV file with one line per click."""
    output = io.StringIO()
    # Write to memory, not disk: the worker uploads the bytes to MinIO.
    writer = csv.writer(output)
    writer.writerow(["Clicked at", "Link title", "Short code", "Referrer", "Device"])
    for row in rows:
        writer.writerow(
            [
                _time_label(row["clicked_at"]),
                row["title"] or "",
                row["code"],
                row["referrer"] or "",
                row["device"],
            ]
        )
    return output.getvalue().encode("utf-8")


def build_pdf(rows, report):
    """Return a small PDF with a day chart and a click table."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing

    output = io.BytesIO()
    # Layout: title, chart, then the table of clicks.
    document = SimpleDocTemplate(output, pagesize=letter)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Snip click report", styles["Title"]),
        Paragraph(
            f"Workspace: {report['workspace_id']} &nbsp; | &nbsp; "
            f"Dates: {report['date_from']} to {report['date_to']}",
            styles["Normal"],
        ),
        Spacer(1, 12),
        _day_chart(rows, Drawing, VerticalBarChart, colors),
        Spacer(1, 12),
    ]

    # Header row first, then one row per click.
    table_data = [["Clicked at", "Link", "Referrer", "Device"]]
    for row in rows:
        table_data.append(
            [
                _time_label(row["clicked_at"]),
                _short(row["title"] or row["code"], 34),
                _short(row["referrer"] or "-", 34),
                row["device"],
            ]
        )
    # Show an explicit "No clicks" row so an empty report is not blank.
    if len(table_data) == 1:
        table_data.append(["No clicks", "-", "-", "-"])

    table = Table(table_data, repeatRows=1, colWidths=[110, 150, 180, 70])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172554")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
            ]
        )
    )
    story.append(table)
    document.build(story)
    return output.getvalue()


def _day_chart(rows, Drawing, VerticalBarChart, colors):
    """Draw the clicks-per-day bar chart above the table."""
    # Count clicks per day for the bars.
    counts = defaultdict(int)
    for row in rows:
        counts[_day_label(row["clicked_at"])] += 1

    days = sorted(counts)
    if not days:
        days = ["No clicks"]
        counts[days[0]] = 0

    chart = VerticalBarChart()
    chart.x = 35
    chart.y = 30
    chart.height = 110
    chart.width = 385
    chart.data = [[counts[day] for day in days]]
    chart.categoryAxis.categoryNames = days
    chart.categoryAxis.labels.angle = 30
    chart.categoryAxis.labels.boxAnchor = "ne"
    chart.valueAxis.valueMin = 0
    chart.bars[0].fillColor = colors.HexColor("#2563eb")

    drawing = Drawing(430, 170)
    drawing.add(chart)
    return drawing


def _time_label(value):
    """Show a click time without the noisy microseconds."""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)[:16]


def _day_label(value):
    """Show only the calendar day of a click."""
    if hasattr(value, "date"):
        return value.date().isoformat()
    return str(value)[:10]


def _short(value, limit):
    """Keep report table cells short enough to fit on the page."""
    return value if len(value) <= limit else value[: limit - 1] + "…"
