from __future__ import annotations
import csv, io
from decimal import Decimal
from typing import Any

# Minimal pure-Python PDF (single-page-ish, simple text). Enough for a synthesis report.

def _pdf_escape(s: str) -> str:
    return s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def build_simple_pdf(title: str, meta: list[tuple[str,str]], sections: list[tuple[str, list[str]]]) -> bytes:
    # Very small PDF with Helvetica, one or more pages.
    lines = []
    def add(t=""):
        lines.append(str(t))
    add(title)
    add("")
    for k,v in meta:
        add(f"{k}: {v}")
    add("")
    for sec_title, sec_lines in sections:
        add(sec_title)
        add("-" * min(80, max(10, len(sec_title))))
        for l in sec_lines:
            add(l)
        add("")

    # paginate lines
    max_lines = 45
    pages = [lines[i:i+max_lines] for i in range(0, max(1,len(lines)), max_lines)] or [[""]]

    objects = []
    def obj(content: str) -> int:
        objects.append(content)
        return len(objects)

    font_obj = obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids = []
    content_ids = []
    for page_lines in pages:
        text = "BT /F1 9 Tf 40 800 Td 12 TL "
        first = True
        for ln in page_lines:
            ln = (ln or "").replace('\r',' ').replace('\n',' ')[:140]
            if not first:
                text += "T* "
            text += f"({_pdf_escape(ln)}) Tj "
            first = False
        text += "ET"
        stream = text.encode('latin-1', errors='replace')
        content_id = obj(f"<< /Length {len(stream)} >>\nstream\n".encode('latin-1') + stream + b"\nendstream")
        content_ids.append(content_id)
        page_ids.append(None)  # placeholder

    pages_obj_num = len(objects) + len(pages) + 1  # approx; we'll build properly
    # rebuild with correct refs
    objects = []
    font_obj = obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    # reserve pages obj
    pages_obj = obj("")  # placeholder
    page_obj_nums = []
    content_obj_nums = []
    for page_lines in pages:
        # content
        text = "BT /F1 9 Tf 40 800 Td 12 TL "
        first = True
        for ln in page_lines:
            ln = (ln or "").replace('\r',' ').replace('\n',' ')[:140]
            if not first:
                text += "T* "
            text += f"({_pdf_escape(ln)}) Tj "
            first = False
        text += "ET"
        stream = text.encode('latin-1', errors='replace')
        content_obj_nums.append(obj(f"<< /Length {len(stream)} >>\nstream\n".encode('latin-1') + stream + b"\nendstream"))
    for cnum in content_obj_nums:
        page_obj_nums.append(obj(f"<< /Type /Page /Parent {pages_obj} 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font_obj} 0 R >> >> /Contents {cnum} 0 R >>"))
    kids = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects[pages_obj-1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_nums)} >>"
    catalog_obj = obj(f"<< /Type /Catalog /Pages {pages_obj} 0 R >>")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    xref = []
    for i, content in enumerate(objects, start=1):
        xref.append(out.tell())
        out.write(f"{i} 0 obj\n".encode('latin-1'))
        if isinstance(content, bytes):
            out.write(content)
        else:
            out.write(content.encode('latin-1', errors='replace'))
        out.write(b"\nendobj\n")
    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects)+1}\n".encode('latin-1'))
    out.write(b"0000000000 65535 f \n")
    for pos in xref:
        out.write(f"{pos:010d} 00000 n \n".encode('latin-1'))
    out.write(f"trailer\n<< /Size {len(objects)+1} /Root {catalog_obj} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode('latin-1'))
    return out.getvalue()


def csv_response(rows: list[list[Any]], filename: str):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    for r in rows:
        w.writerow(r)
    buf.seek(0)
    return buf.getvalue(), filename
