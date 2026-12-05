#!/usr/bin/env python3
"""shotcrop.py - take a series of screenshots (pressing a key between each),
crop them to the content, and OCR them to text. Terminal UI; the app itself
needs only the Python standard library (Pillow/Tesseract are optional extras).

Needs:
  screenshots: grim (Wayland) or maim / scrot / import (X11)
  key presses: wtype (Wayland) or xdotool (X11)
  cropping:    ImageMagick (magick or convert)
  auto-crop:   Pillow (pip install pillow) - only for "auto" crop mode
  OCR:         tesseract + language data (e.g. fas for Persian, eng); Pillow
               is also used to re-read lines Tesseract garbles (see ocr_image)

Keys:  Up/Down = move   Enter = edit / toggle / run   q = quit
       While editing: Enter = accept, Esc = cancel
"""
import csv
import curses
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime

CONFIG = os.path.expanduser("~/.config/shotcrop.json")

# (key, label, default, kind)  kind: str | int | float | bool | geom
FIELDS = [
    ("workspace", "Workspace folder", "~/workspace", "str"),
    ("count", "Number of shots", "5", "int"),
    ("delay", "Delay between shots (s)", "2", "float"),
    ("start_delay", "Countdown before start (s)", "5", "float"),
    ("key", "Key to press between shots", "Left", "str"),
    ("crop", "Crop after capture", "yes", "bool"),
    ("mode", "Crop mode (Enter toggles)", "auto", "choice"),
    ("tolerance", "Auto: colour tolerance 0-255", "4", "int"),
    ("inset", "Auto: shrink edges by (px)", "0", "int"),
    ("color", "Auto: panel colour #rrggbb", "", "str"),
    ("geometry", "Manual: crop WxH+X+Y", "1300x800+110+200", "geom"),
    ("outdir", "Cropped subfolder", "cropped", "str"),
    ("ocr", "OCR text after capture", "yes", "bool"),
    ("ocr_lang", "OCR languages (e.g. fas+eng)", "fas+eng", "str"),
    ("ocr_psm", "OCR layout mode (psm; 3=auto)", "3", "int"),
    ("ocr_tessdata", "OCR tessdata folder (blank=system)", "", "str"),
]
CHOICES = {"mode": ("auto", "manual")}
HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")
LANG_RE = re.compile(r"^[A-Za-z0-9_]+(\+[A-Za-z0-9_]+)*$")
GEOM_RE = re.compile(r"^\d+x\d+\+\d+\+\d+$")


# ---------- settings ----------
def load_values():
    vals = {k: d for k, _, d, _ in FIELDS}
    try:
        with open(CONFIG) as f:
            vals.update({k: str(v) for k, v in json.load(f).items() if k in vals})
    except (OSError, ValueError):
        pass
    return vals


def save_values(vals):
    try:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, "w") as f:
            json.dump(vals, f, indent=2)
    except OSError:
        pass


def validate(vals):
    """Return (settings dict, error string or None)."""
    try:
        s = {
            "workspace": os.path.expanduser(vals["workspace"].strip()),
            "count": int(vals["count"]),
            "delay": float(vals["delay"]),
            "start_delay": float(vals["start_delay"]),
            "key": vals["key"].strip(),
            "crop": vals["crop"].strip().lower() in ("yes", "y", "true", "1"),
            "mode": vals["mode"].strip().lower(),
            "tolerance": int(vals["tolerance"]),
            "inset": int(vals["inset"]),
            "color": vals["color"].strip(),
            "geometry": vals["geometry"].strip(),
            "outdir": vals["outdir"].strip(),
            "ocr": vals["ocr"].strip().lower() in ("yes", "y", "true", "1"),
            "ocr_lang": vals["ocr_lang"].strip(),
            "ocr_psm": int(vals["ocr_psm"]),
            "ocr_tessdata": os.path.expanduser(vals["ocr_tessdata"].strip()),
        }
    except ValueError:
        return None, ("Count, tolerance, shrink and OCR psm must be whole numbers; "
                      "delays must be numbers.")
    if s["count"] < 1:
        return None, "Number of shots must be at least 1."
    if s["delay"] < 0 or s["start_delay"] < 0:
        return None, "Delays can't be negative."
    if not s["key"]:
        return None, "Key can't be empty."
    if s["crop"]:
        if s["mode"] == "auto":
            if not 0 <= s["tolerance"] <= 255:
                return None, "Colour tolerance must be between 0 and 255."
            if s["inset"] < 0:
                return None, "Shrink can't be negative."
            if s["color"] and not HEX_RE.match(s["color"]):
                return None, "Panel colour must look like #f6efde (or be blank)."
        elif not GEOM_RE.match(s["geometry"]):
            return None, "Crop geometry must look like 1300x800+110+200."
        if not s["outdir"]:
            return None, "Cropped subfolder can't be empty."
    if s["ocr"]:
        if not LANG_RE.match(s["ocr_lang"]):
            return None, "OCR languages must look like fas+eng."
        if not 0 <= s["ocr_psm"] <= 13:
            return None, "OCR psm must be between 0 and 13."
        if s["ocr_tessdata"] and not os.path.isdir(s["ocr_tessdata"]):
            return None, "OCR tessdata folder doesn't exist."
    return s, None


# ---------- capture / key / crop ----------
def is_wayland():
    return os.environ.get("XDG_SESSION_TYPE", "") == "wayland"


def capture(path):
    if is_wayland() and shutil.which("grim"):
        cmds = [["grim", "-o", "all", path], ["grim", path]]
    else:
        cmds = [
            c for c in (
                ["maim", path],
                ["scrot", "-o", path],
                ["import", "-window", "root", path],
            ) if shutil.which(c[0])
        ]
        if shutil.which("grim"):
            cmds += [["grim", path]]
    if not cmds:
        raise RuntimeError("No screenshot tool found (install grim, maim or scrot).")
    for cmd in cmds:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(path):
            return
    raise RuntimeError("Screenshot command failed.")


def press_key(key):
    if is_wayland() and shutil.which("wtype"):
        cmd = ["wtype", "-k", key.lower()]
    elif shutil.which("xdotool"):
        cmd = ["xdotool", "key", key]
    else:
        raise RuntimeError("No key-press tool found (install wtype or xdotool).")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Key press failed: {r.stderr.strip() or cmd[0]}")


def im_command():
    if shutil.which("magick"):
        return ["magick"]
    if shutil.which("convert"):
        return ["convert"]
    return None


def _pixels(img):
    """Pixel values of a single-band image (getdata() is going away in Pillow 14)."""
    getter = getattr(img, "get_flattened_data", None) or img.getdata
    return list(getter())


def detect_panel(path, tol, inset, color_hex=""):
    """Find the big flat-coloured panel (e.g. the reader's text area).

    Uses the most common colour in the image (or color_hex if given), builds a
    mask of pixels matching it within `tol`, then takes the extent of rows and
    columns that are mostly that colour. Returns (geometry, (r, g, b)).
    """
    try:
        from PIL import Image, ImageChops
    except ImportError:
        raise RuntimeError("Auto-crop needs Pillow: pip install pillow")
    box = getattr(Image, "Resampling", Image).BOX

    img = Image.open(path).convert("RGB")
    w, h = img.size
    if color_hex:
        c = color_hex.lstrip("#")
        color = (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    else:
        color = max(img.getcolors(maxcolors=w * h))[1]

    diff = ImageChops.difference(img, Image.new("RGB", img.size, color))
    r, g, b = diff.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mask = worst.point(lambda v: 255 if v <= tol else 0)

    def span(values):
        peak = max(values)
        if peak == 0:
            return None
        idx = [i for i, v in enumerate(values) if v >= peak * 0.5]
        return idx[0], idx[-1]

    xs = span(_pixels(mask.resize((w, 1), box)))
    ys = span(_pixels(mask.resize((1, h), box)))
    if xs is None or ys is None:
        raise RuntimeError("Auto-crop found no panel; try a different colour/tolerance.")
    x0, x1 = xs[0] + inset, xs[1] - inset
    y0, y1 = ys[0] + inset, ys[1] - inset
    if x1 <= x0 or y1 <= y0:
        raise RuntimeError("Auto-crop area is empty; reduce the shrink value.")
    return f"{x1 - x0 + 1}x{y1 - y0 + 1}+{x0}+{y0}", color


# ---------- OCR ----------
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
LATIN_RE = re.compile(r"[A-Za-z]")
LATIN_CONF_LIMIT = 75.0   # Latin words below this confidence inside Persian lines are suspect
PERSIAN_SHARE = 0.6       # a line counts as "Persian" if >= 60% of its letters are Arabic-script


def run_tesseract(args, tessdata="", merge=False):
    env = dict(os.environ)
    if tessdata:
        env["TESSDATA_PREFIX"] = tessdata
    try:
        r = subprocess.run(["tesseract"] + args, capture_output=True, text=True,
                           encoding="utf-8", env=env)
    except FileNotFoundError:
        raise RuntimeError("tesseract not found (install tesseract-ocr).")
    if r.returncode != 0:
        tail = (r.stderr or "").strip().splitlines()
        raise RuntimeError("tesseract failed: " + (tail[-1] if tail else "unknown error"))
    return r.stdout + (r.stderr if merge else "")


def check_langs(langs, tessdata=""):
    """Raise RuntimeError if tesseract or any requested language data is missing."""
    out = run_tesseract(["--list-langs"], tessdata, merge=True)
    have = {ln.strip() for ln in out.splitlines()[1:] if ln.strip()}
    missing = [l for l in langs.split("+") if l not in have]
    if missing:
        where = tessdata or "the system tessdata folder"
        raise RuntimeError(
            f"OCR language data missing in {where}: {', '.join(missing)}. "
            f"Install it (e.g. apt install tesseract-ocr-{missing[0]}) or download "
            f"{missing[0]}.traineddata into your tessdata folder.")


def _parse_tsv_lines(tsv_text):
    """Tesseract TSV -> ordered list of {key, bbox, words[(text, conf)]}."""
    lines = {}
    for row in csv.reader(io.StringIO(tsv_text), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(row) < 12 or not row[0].isdigit():
            continue
        level, key = int(row[0]), (row[2], row[3], row[4])  # block, paragraph, line
        if level == 4:
            lines.setdefault(key, {"key": key, "words": []})["bbox"] = tuple(int(v) for v in row[6:10])
        elif level == 5 and row[11].strip():
            lines.setdefault(key, {"key": key, "words": []})["words"].append(
                (row[11].strip(), float(row[10])))
    return [ln for ln in lines.values() if ln["words"]]


def _persian_share(text):
    ar, la = len(ARABIC_RE.findall(text)), len(LATIN_RE.findall(text))
    return ar / (ar + la) if ar + la else 0.0


def _suspicious(words):
    """A mostly-Persian line containing low-confidence Latin words."""
    text = " ".join(w for w, _ in words)
    if _persian_share(text) < PERSIAN_SHARE:
        return False
    return any(LATIN_RE.search(w) and c < LATIN_CONF_LIMIT for w, c in words)


def _fix_persian_punct(text):
    """In Persian lines, use Persian comma / semicolon / question mark."""
    if _persian_share(text) < PERSIAN_SHARE:
        return text
    text = re.sub(r"(?<=[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]),", "\u060c", text)
    text = re.sub(r"(?<=[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]);", "\u061b", text)
    text = re.sub(r"(?<=[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF])\?", "\u061f", text)
    return text


def ocr_image(path, langs, tessdata="", psm=3):
    """OCR one image. Returns (text, number_of_lines_re-read).

    With several languages (e.g. fas+eng) Tesseract sometimes turns blurry
    Persian words into random Latin letters. So: run once with all languages,
    and for any mostly-Persian line that contains low-confidence Latin words,
    re-read just that line with the first language alone. Real English in
    mixed or English lines is left alone.
    """
    tsv = run_tesseract([path, "stdout", "-l", langs, "--psm", str(psm),
                         "-c", "tessedit_create_tsv=1"], tessdata)
    lines = _parse_tsv_lines(tsv)
    primary = langs.split("+")[0]

    img = None
    if "+" in langs:
        try:
            from PIL import Image
            img = Image.open(path).convert("RGB")
        except ImportError:
            pass

    out, last_par, fixed = [], None, 0
    for ln in lines:
        text = " ".join(w for w, _ in ln["words"])
        if img is not None and "bbox" in ln and _suspicious(ln["words"]):
            x, y, w, h = ln["bbox"]
            pad = 6
            crop = img.crop((max(0, x - pad), max(0, y - pad),
                             min(img.width, x + w + pad), min(img.height, y + h + pad)))
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "line.png")
                crop.save(p)
                redo = run_tesseract([p, "stdout", "-l", primary, "--psm", "7"], tessdata).strip()
            if redo:
                text, fixed = redo, fixed + 1
        par = ln["key"][:2]
        if last_par is not None and par != last_par:
            out.append("")          # blank line between paragraphs
        out.append(_fix_persian_punct(text))
        last_par = par
    return "\n".join(out).strip() + "\n", fixed


# ---------- drawing helpers ----------
def put(win, y, x, text, attr=0):
    h, w = win.getmaxyx()
    if 0 <= y < h and x < w:
        try:
            win.addstr(y, x, text[: max(0, w - x - 1)], attr)
        except curses.error:
            pass


def edit_text(win, y, x, initial, width):
    """Inline single-line editor. Returns new string, or None if cancelled."""
    buf = list(initial)
    curses.curs_set(1)
    try:
        while True:
            put(win, y, x, " " * width)
            shown = "".join(buf)[-(width - 1):]
            put(win, y, x, shown, curses.A_UNDERLINE)
            win.move(y, min(x + len(shown), x + width - 1))
            win.refresh()
            ch = win.get_wch()
            if ch in ("\n", "\r") or ch == curses.KEY_ENTER:
                return "".join(buf)
            if ch == "\x1b":
                return None
            if ch in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                if buf:
                    buf.pop()
            elif ch == "\x15":  # Ctrl-U clears
                buf.clear()
            elif isinstance(ch, str) and ch.isprintable():
                buf.append(ch)
    finally:
        curses.curs_set(0)


# ---------- screens ----------
def form_screen(stdscr, vals):
    """Returns settings dict to run with, or None to quit."""
    sel = 0
    msg = ""
    n = len(FIELDS)
    label_w = max(len(l) for _, l, _, _ in FIELDS) + 2
    while True:
        stdscr.erase()
        put(stdscr, 0, 2, "shotcrop - screenshot series + crop + OCR", curses.A_BOLD)
        put(stdscr, 1, 2, "Up/Down move | Enter edit/toggle | q quit", curses.A_DIM)
        for i, (k, label, _, kind) in enumerate(FIELDS):
            y = 3 + i
            attr = curses.A_REVERSE if i == sel else 0
            put(stdscr, y, 2, f"{label:<{label_w}}", attr)
            put(stdscr, y, 2 + label_w + 1, vals[k], curses.A_BOLD if i == sel else 0)
        y = 3 + n + 1
        run_attr = curses.A_REVERSE | curses.A_BOLD if sel == n else curses.A_BOLD
        put(stdscr, y, 2, "[ Run ]", run_attr)
        if msg:
            put(stdscr, y + 2, 2, msg, curses.A_BOLD)
        stdscr.refresh()

        ch = stdscr.get_wch()
        if ch in (curses.KEY_UP, "k"):
            sel = (sel - 1) % (n + 1)
        elif ch in (curses.KEY_DOWN, "j", "\t"):
            sel = (sel + 1) % (n + 1)
        elif ch in ("q", "Q"):
            return None
        elif ch in ("\n", "\r", curses.KEY_ENTER, " "):
            msg = ""
            if sel == n:
                s, err = validate(vals)
                if err:
                    msg = err
                else:
                    save_values(vals)
                    return s
                continue
            k, _, _, kind = FIELDS[sel]
            if kind == "bool":
                vals[k] = "no" if vals[k].lower() in ("yes", "y", "true", "1") else "yes"
            elif kind == "choice":
                opts = CHOICES[k]
                vals[k] = opts[(opts.index(vals[k]) + 1) % len(opts)] if vals[k] in opts else opts[0]
            elif ch != " ":
                x = 2 + label_w + 1
                new = edit_text(stdscr, 3 + sel, x, vals[k], max(10, stdscr.getmaxyx()[1] - x - 2))
                if new is not None:
                    vals[k] = new


class RunView:
    def __init__(self, stdscr):
        self.scr = stdscr
        self.lines = []
        self.status = ""

    def log(self, text):
        self.lines.append(text)
        self.draw()

    def draw(self):
        s = self.scr
        s.erase()
        h, _ = s.getmaxyx()
        put(s, 0, 2, "shotcrop - running (Ctrl-C to abort)", curses.A_BOLD)
        put(s, 1, 2, self.status, curses.A_BOLD)
        visible = max(1, h - 4)
        for i, line in enumerate(self.lines[-visible:]):
            put(s, 3 + i, 2, line)
        s.refresh()


def run_screen(stdscr, s):
    view = RunView(stdscr)
    curses.curs_set(0)
    shots = []
    try:
        # sanity checks up front
        im = None
        if s["crop"]:
            im = im_command()
            if im is None:
                view.log("ERROR: ImageMagick not found (need 'magick' or 'convert').")
                return finish(stdscr, view)
            if s["mode"] == "auto":
                try:
                    import PIL  # noqa: F401
                except ImportError:
                    view.log("ERROR: auto-crop needs Pillow (pip install pillow), "
                             "or switch Crop mode to manual.")
                    return finish(stdscr, view)

        if s["ocr"]:
            check_langs(s["ocr_lang"], s["ocr_tessdata"])
            if "+" in s["ocr_lang"]:
                try:
                    import PIL  # noqa: F401
                except ImportError:
                    view.log("Note: Pillow missing, so stray Latin letters in Persian lines "
                             "won't be auto-corrected (pip install pillow).")

        os.makedirs(s["workspace"], exist_ok=True)

        # countdown so you can focus the target window
        view.log(f"Switch to the window you want to capture...")
        end = time.time() + s["start_delay"]
        while True:
            left = end - time.time()
            if left <= 0:
                break
            view.status = f"Starting in {left:0.0f}s"
            view.draw()
            time.sleep(min(0.2, left))

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        for i in range(s["count"]):
            path = os.path.join(s["workspace"], f"shot_{ts}_{i + 1:03d}.png")
            view.status = f"Capturing {i + 1}/{s['count']}"
            view.draw()
            capture(path)
            shots.append(path)
            view.log(f"[{i + 1}/{s['count']}] saved {os.path.basename(path)} "
                     f"({os.path.getsize(path) // 1024} KB)")
            if i < s["count"] - 1:
                press_key(s["key"])
                time.sleep(s["delay"])

        inputs = list(shots)   # what gets OCR'd: cropped file if cropping worked
        out = None
        if s["crop"]:
            geometry = s["geometry"]
            if s["mode"] == "auto":
                view.status = "Detecting crop area"
                view.draw()
                geometry, col = detect_panel(shots[0], s["tolerance"], s["inset"], s["color"])
                view.log(f"Auto crop {geometry} (colour #{col[0]:02x}{col[1]:02x}{col[2]:02x}, "
                         f"from first shot)")
            out = os.path.join(s["workspace"], s["outdir"])
            os.makedirs(out, exist_ok=True)
            for i, path in enumerate(shots):
                view.status = f"Cropping {i + 1}/{len(shots)}"
                view.draw()
                dest = os.path.join(out, os.path.basename(path))
                r = subprocess.run(
                    im + [path, "-crop", geometry, "+repage", dest],
                    capture_output=True, text=True,
                )
                if r.returncode != 0:
                    view.log(f"crop FAILED for {os.path.basename(path)}: {r.stderr.strip()}")
                else:
                    inputs[i] = dest
                    view.log(f"cropped -> {s['outdir']}/{os.path.basename(path)}")

        txt_path = None
        if s["ocr"]:
            txt_path = os.path.join(s["workspace"], f"ocr_{ts}.txt")
            parts = []
            for i, path in enumerate(inputs):
                view.status = f"OCR {i + 1}/{len(inputs)} (a few seconds each)"
                view.draw()
                text, fixed = ocr_image(path, s["ocr_lang"], s["ocr_tessdata"], s["ocr_psm"])
                parts.append(f"[page {i + 1}]\n{text}")
                view.log(f"OCR {os.path.basename(path)}: {len(text.strip())} chars"
                         + (f", {fixed} line(s) re-read" if fixed else ""))
                with open(txt_path, "w", encoding="utf-8") as f:   # saved as we go
                    f.write("\n".join(parts))

        view.log(f"Cropped images: {out}" if out else f"Screenshots: {s['workspace']}")
        if txt_path:
            view.log(f"OCR text: {txt_path}")
        view.log("Done.")
    except KeyboardInterrupt:
        view.log("Aborted.")
    except RuntimeError as e:
        view.log(f"ERROR: {e}")
    return finish(stdscr, view)


def finish(stdscr, view):
    view.status = "Finished - press any key to go back"
    view.draw()
    stdscr.get_wch()


def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    vals = load_values()
    while True:
        settings = form_screen(stdscr, vals)
        if settings is None:
            return
        run_screen(stdscr, settings)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
