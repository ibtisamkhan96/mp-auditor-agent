"""Markdown answer to a formatted Word report."""

import datetime
import re


def _add_inline(paragraph, text):
    for part in re.split(r"(\*\*.+?\*\*)", text):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            paragraph.add_run(part[2:-2]).bold = True
        elif part:
            paragraph.add_run(part)


def markdown_to_docx(md, out_path, title="Materials Project Audit Report",
                     author="Ibtisam Ahmed Khan"):
    from docx import Document
    doc = Document()
    doc.add_heading(title, level=0)
    meta = doc.add_paragraph()
    meta.add_run(f"Prepared by: {author}").italic = True
    meta.add_run(f"     Date: {datetime.date.today().isoformat()}").italic = True
    doc.add_paragraph().add_run(
        "An auditing aid based on computed Materials Project data, not ground truth. "
        "Verify flagged values against experimental literature before using them in design work."
    ).italic = True
    doc.add_paragraph()
    for raw in md.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("### "):
            doc.add_heading(line[4:].strip(), level=2)
        elif line.startswith("## "):
            doc.add_heading(line[3:].strip(), level=1)
        elif line.startswith("# "):
            doc.add_heading(line[2:].strip(), level=1)
        elif re.match(r"^\s*[-*]\s+", line):
            _add_inline(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*]\s+", "", line))
        elif re.match(r"^\s*\d+\.\s+", line):
            _add_inline(doc.add_paragraph(style="List Number"), re.sub(r"^\s*\d+\.\s+", "", line))
        else:
            _add_inline(doc.add_paragraph(), line)
    doc.save(out_path)
    return out_path
