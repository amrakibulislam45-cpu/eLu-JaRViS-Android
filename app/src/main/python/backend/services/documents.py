"""
Document creation & reading: PDF, Word (DOCX), Excel (XLSX), PowerPoint (PPTX), CSV, TXT.

Libraries (installed by install.sh): pypdf, fpdf2, openpyxl, python-docx, python-pptx.
Each one is imported lazily so a missing optional library only disables that format
(with a clear message) instead of crashing the app.
"""
import csv
import io
import re
import statistics
import time
from pathlib import Path

from .. import config


class DocError(Exception):
    pass


def _need(module: str, pip_name: str):
    try:
        return __import__(module)
    except ImportError:
        raise DocError(f"'{pip_name}' লাইব্রেরি ইনস্টল নেই। এই app build-এ প্রয়োজনীয় Python dependency bundled থাকার কথা; Build configuration যাচাই করুন")


def _out_path(name: str, ext: str) -> Path:
    safe = re.sub(r"[^\w\-\u0980-\u09FF ]+", "", name or "document").strip().replace(" ", "_")[:60] or "document"
    return config.GENERATED_DIR / f"{safe}_{int(time.time())}.{ext}"


# ---------------- Reading ----------------
def pdf_text_from_bytes(data: bytes, max_pages: int = 60) -> str:
    pypdf = _need("pypdf", "pypdf")
    reader = pypdf.PdfReader(io.BytesIO(data))
    pages = []
    for i, page in enumerate(reader.pages[:max_pages]):
        pages.append(f"--- Page {i + 1} ---\n{page.extract_text() or ''}")
    return "\n".join(pages).strip()


def read_any(path: Path, max_chars: int = 40000) -> dict:
    path = Path(path)
    if not path.is_file():
        raise DocError("এটি কোনো ফাইল নয় (ফোল্ডার বা অনুপস্থিত) — একটি ফাইল বেছে নিন")
    ext = path.suffix.lower()
    info = {"name": path.name, "type": ext.lstrip("."), "size": path.stat().st_size}
    if ext == ".pdf":
        text = pdf_text_from_bytes(path.read_bytes())
    elif ext == ".docx":
        docx = _need("docx", "python-docx")
        d = docx.Document(str(path))
        text = "\n".join(p.text for p in d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                text += "\n" + " | ".join(c.text for c in row.cells)
    elif ext in (".xlsx", ".xlsm"):
        a = analyze_spreadsheet(path)
        info["analysis"] = a
        text = a["preview_text"]
    elif ext == ".csv":
        a = analyze_spreadsheet(path)
        info["analysis"] = a
        text = a["preview_text"]
    elif ext == ".pptx":
        pptx = _need("pptx", "python-pptx")
        prs = pptx.Presentation(str(path))
        chunks = []
        for i, slide in enumerate(prs.slides, 1):
            texts = [sh.text_frame.text for sh in slide.shapes if sh.has_text_frame]
            chunks.append(f"--- Slide {i} ---\n" + "\n".join(texts))
        text = "\n".join(chunks)
    else:
        raw = path.read_bytes()[: max_chars * 4]
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")
    info["text"] = text[:max_chars]
    info["truncated"] = len(text) > max_chars
    return info


# ---------------- Spreadsheet analysis ----------------
def _to_number(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str):
        s = v.replace(",", "").replace("৳", "").replace("$", "").strip()
        try:
            return float(s)
        except ValueError:
            return None
    return None


def load_table(path: Path):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(raw)))
        sheet = "csv"
    else:
        openpyxl = _need("openpyxl", "openpyxl")
        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
        ws = wb.active
        sheet = ws.title
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    rows = [r for r in rows if any(c not in (None, "") for c in r)]
    if not rows:
        return sheet, [], []
    header = [str(h) if h not in (None, "") else f"col{i + 1}" for i, h in enumerate(rows[0])]
    data = [list(r) + [None] * (len(header) - len(r)) for r in rows[1:]]
    return sheet, header, data


def analyze_spreadsheet(path: Path) -> dict:
    sheet, header, data = load_table(path)
    cols = []
    for i, name in enumerate(header):
        values = [r[i] for r in data if i < len(r)]
        nums = [n for n in (_to_number(v) for v in values) if n is not None]
        col = {"name": name, "count": len([v for v in values if v not in (None, "")])}
        if nums and len(nums) >= max(1, col["count"] * 0.6):
            col.update({"numeric": True, "sum": round(sum(nums), 4), "mean": round(statistics.mean(nums), 4),
                        "min": min(nums), "max": max(nums),
                        "median": round(statistics.median(nums), 4)})
        else:
            freq = {}
            for v in values:
                if v not in (None, ""):
                    freq[str(v)] = freq.get(str(v), 0) + 1
            col.update({"numeric": False, "unique": len(freq),
                        "top": sorted(freq.items(), key=lambda x: -x[1])[:5]})
        cols.append(col)
    preview = [header] + [[("" if c is None else str(c)) for c in r] for r in data[:25]]
    preview_text = "\n".join(" | ".join(r) for r in preview)
    return {"sheet": sheet, "rows": len(data), "columns": cols, "header": header,
            "preview": preview, "preview_text": preview_text}


# ---------------- Creation ----------------
FONT_CANDIDATES = [
    "/system/fonts/NotoSansBengali-Regular.ttf",
    "/system/fonts/NotoSansBengaliUI-Regular.ttf",
    "/system/fonts/NotoSerifBengali-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
]
LATIN_FONTS = ["/system/fonts/Roboto-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def create_pdf(title: str, content: str) -> Path:
    fpdf = _need("fpdf", "fpdf2")
    pdf = fpdf.FPDF()
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    has_bangla = bool(re.search(r"[\u0980-\u09FF]", title + content))
    font = None
    for f in (FONT_CANDIDATES if has_bangla else []) + LATIN_FONTS:
        if Path(f).exists():
            font = f
            break
    if font:
        pdf.add_font("Main", "", font)
        latin = next((f for f in LATIN_FONTS if Path(f).exists() and f != font), None)
        if has_bangla and latin:  # English letters/digits inside Bangla text
            pdf.add_font("Latin", "", latin)
            pdf.set_fallback_fonts(["Latin"])
        if has_bangla:
            try:
                pdf.set_text_shaping(True)  # needs `pip install uharfbuzz` for correct Bangla joining
            except Exception:
                pass
        pdf.set_font("Main", size=18)
    else:
        pdf.set_font("Helvetica", size=18)
        title = title.encode("latin-1", "replace").decode("latin-1")
        content = content.encode("latin-1", "replace").decode("latin-1")
    pdf.multi_cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font_size(12)
    for para in content.split("\n"):
        pdf.multi_cell(0, 7, para if para.strip() else " ", new_x="LMARGIN", new_y="NEXT")
    out = _out_path(title, "pdf")
    pdf.output(str(out))
    return out


def create_docx(title: str, content: str) -> Path:
    docx = _need("docx", "python-docx")
    d = docx.Document()
    d.add_heading(title, level=1)
    for block in content.split("\n"):
        line = block.rstrip()
        if line.startswith("## "):
            d.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            d.add_heading(line[2:], level=1)
        elif line.startswith(("- ", "* ")):
            d.add_paragraph(line[2:], style="List Bullet")
        elif line:
            d.add_paragraph(line)
    out = _out_path(title, "docx")
    d.save(str(out))
    return out


def create_xlsx(title: str, rows: list) -> Path:
    """rows: list of lists; first row = header."""
    openpyxl = _need("openpyxl", "openpyxl")
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = (title or "Sheet1")[:30]
    for r in rows:
        ws.append([_to_number(c) if _to_number(c) is not None else c for c in r])
    if rows:
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0B3D91")
        for col in ws.columns:
            width = max(len(str(c.value or "")) for c in col) + 2
            ws.column_dimensions[col[0].column_letter].width = min(width, 50)
    out = _out_path(title, "xlsx")
    wb.save(str(out))
    return out


def create_pptx(title: str, slides: list) -> Path:
    """slides: [{"title": str, "bullets": [str]}]"""
    pptx = _need("pptx", "python-pptx")
    from pptx.dml.color import RGBColor
    from pptx.util import Pt
    prs = pptx.Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = title
    if len(s.placeholders) > 1:
        s.placeholders[1].text = "Created by eLu JaRViS"
    for sd in slides:
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        sl.shapes.title.text = sd.get("title", "")
        tf = sl.placeholders[1].text_frame
        tf.clear()
        for i, b in enumerate(sd.get("bullets", [])):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = str(b)
            p.font.size = Pt(20)
            p.font.color.rgb = RGBColor(0x10, 0x20, 0x40)
    out = _out_path(title, "pptx")
    prs.save(str(out))
    return out


def create_text(title: str, content: str, ext: str = "txt") -> Path:
    out = _out_path(title, ext)
    out.write_text(content, encoding="utf-8")
    return out
