"""SpecimenSafe core logic: lookup, grouping, stickers, scanning, AI suggestions."""
import io
import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

DATA_DIR = Path(__file__).parent / "data"
STICKER_W, STICKER_H = 600, 360  # 50 x 30 mm at 300 dpi

FONT_BOLD_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
    "arialbd.ttf",
]
FONT_REG_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "DejaVuSans.ttf",
    "arial.ttf",
]


# ---------- data ----------
def normalize_code(code):
    return (code or "").strip().upper()


def is_valid_format(code):
    """Basic sanity check: 4-20 letters, digits or dashes."""
    return bool(re.fullmatch(r"[A-Z0-9\-]{4,20}", normalize_code(code)))


def load_patients():
    df = pd.read_csv(DATA_DIR / "patients.csv", dtype=str).fillna("")
    df["barcode"] = df["barcode"].map(normalize_code)
    return df


def fetch_patients(url=""):
    """Load patients from the separate hospital database (a CSV URL).

    Falls back to the local copy if the URL is empty or unreachable.
    Returns (dataframe, "remote" | "local").
    """
    if url:
        try:
            df = pd.read_csv(url, dtype=str).fillna("")
            if {"barcode", "full_name", "age", "gender"} <= set(df.columns):
                df["barcode"] = df["barcode"].map(normalize_code)
                return df, "remote"
        except Exception:
            pass
    return load_patients(), "local"


def load_tests():
    return pd.read_csv(DATA_DIR / "tests.csv", dtype=str).fillna("")


def lookup_patient(code, df=None):
    """Return patient dict for a barcode, or None if invalid / not found."""
    code = normalize_code(code)
    if not code:
        return None
    df = load_patients() if df is None else df
    row = df[df["barcode"] == code]
    return None if row.empty else row.iloc[0].to_dict()


def group_by_tube(test_ids):
    """Group selected tests by collection tube -> one sticker per tube."""
    tests = load_tests().set_index("test_id")
    groups = {}
    for tid in test_ids:
        if tid not in tests.index:
            continue
        t = tests.loc[tid]
        g = groups.setdefault(t["tube"], {"color": t["tube_color"], "tests": []})
        g["tests"].append(t["test_name"])
    return groups


# ---------- stickers ----------
def _font(paths, size):
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _fit(draw, text, paths, max_w, start, minimum=22):
    size = start
    while size > minimum:
        f = _font(paths, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(paths, minimum)


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split(", "):
        trial = f"{cur}, {word}" if cur else word
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            lines.append(cur + ",")
            cur = word
    lines.append(cur)
    return lines


def _barcode_image(code, width, height=None):
    import barcode
    from barcode.writer import ImageWriter

    bc = barcode.get("code128", code, writer=ImageWriter())
    img = bc.render({"write_text": False, "module_height": 8.0, "quiet_zone": 1.0,
                     "module_width": 0.25, "dpi": 300}).convert("RGB")
    height = height or max(1, int(img.height * width / img.width))
    return img.resize((width, height))


def make_sticker(patient, tube, color, tests, when=None):
    """Draw one sticker: full name, age, tube/test type, time (no barcode)."""
    when = when or datetime.now()
    img = Image.new("RGB", (STICKER_W, STICKER_H), "white")
    d = ImageDraw.Draw(img)
    pad = 18
    d.rectangle([0, 0, STICKER_W - 1, STICKER_H - 1], outline="black", width=4)
    d.rectangle([0, 0, 26, STICKER_H - 1], fill=color)  # tube colour strip

    x = pad + 22
    w = STICKER_W - pad - x
    name = patient["full_name"].upper()
    d.text((x, pad), name, font=_fit(d, name, FONT_BOLD_PATHS, w, 60), fill="black")

    d.text((x, pad + 80), f"Age: {patient['age']} years", font=_font(FONT_BOLD_PATHS, 38), fill="black")
    d.text((x, pad + 136), tube.upper(), font=_font(FONT_BOLD_PATHS, 28), fill=color)

    tfont = _font(FONT_BOLD_PATHS, 32)
    y = pad + 176
    for line in _wrap(d, ", ".join(tests), tfont, w)[:3]:
        d.text((x, y), line, font=tfont, fill="black")
        y += 38

    d.text((x, STICKER_H - pad - 26), when.strftime("%d-%b-%Y %H:%M"), font=_font(FONT_REG_PATHS, 22), fill="black")
    return img


def stickers_for(patient, test_ids, when=None):
    """One sticker per tube. Returns list of (tube, tests, image)."""
    out = []
    for tube, g in group_by_tube(test_ids).items():
        out.append((tube, g["tests"], make_sticker(patient, tube, g["color"], g["tests"], when)))
    return out


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def pdf_bytes(images):
    """All stickers in one PDF, one per page (50x30 mm) - ready to print."""
    buf = io.BytesIO()
    imgs = [i.convert("RGB") for i in images]
    imgs[0].save(buf, "PDF", save_all=True, append_images=imgs[1:], resolution=300)
    return buf.getvalue()


def demo_barcode_png(code):
    img = _barcode_image(code, 600)
    canvas = Image.new("RGB", (640, img.height + 70), "white")
    canvas.paste(img, (20, 15))
    d = ImageDraw.Draw(canvas)
    d.text((20, img.height + 25), code, font=_font(FONT_BOLD_PATHS, 28), fill="black")
    return canvas


# ---------- scanning ----------
def decode_barcode(pil_image):
    """Read a barcode from an image. Returns text or None."""
    try:
        from pyzbar.pyzbar import decode
    except Exception:
        return None
    results = decode(pil_image.convert("RGB")) or decode(pil_image.convert("L"))
    return results[0].data.decode("utf-8") if results else None


# ---------- test suggestion (AI + offline fallback) ----------
def suggest_keyword(text):
    """Offline matching: no API needed. Returns list of test_ids."""
    low = f" {text.lower()} "
    found = []
    for _, t in load_tests().iterrows():
        names = [t["test_name"].lower()] + [a.strip() for a in t["aliases"].split(";") if a.strip()]
        for n in names:
            if re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", low):
                found.append(t["test_id"])
                break
    return found


def suggest_ai(text, api_key, model="llama-3.3-70b-versatile"):
    """Ask Groq to map prescription text to catalogue test IDs.

    Only the prescription text is sent (never patient names).
    Returns a list of valid test_ids. Raises on API failure.
    """
    from groq import Groq

    tests = load_tests()
    catalogue = "\n".join(f"{r.test_id}: {r.test_name} (also: {r.aliases})" for r in tests.itertuples())
    prompt = (
        "You help laboratory staff. Match the prescription text to tests from this catalogue ONLY.\n"
        f"Catalogue:\n{catalogue}\n\nPrescription text:\n\"\"\"{text}\"\"\"\n\n"
        'Reply with JSON only: {"test_ids": ["ID1", "ID2"]}. Use only IDs from the catalogue. '
        "If nothing matches, reply {\"test_ids\": []}."
    )
    resp = Groq(api_key=api_key).chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        response_format={"type": "json_object"},
    )
    data = json.loads(resp.choices[0].message.content)
    valid = set(tests["test_id"])
    return [t for t in data.get("test_ids", []) if t in valid]
