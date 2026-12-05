# shotcrop
built to steal books from taaghche. knowledge must be free.

```
countdown ─► [ screenshot ─► press key ─► wait ] × N ─► find crop area ─► crop all ─► OCR each ─► ocr_<time>.txt
```

## Features

- **Terminal UI, no GUI.** One form with all settings, remembered between runs.
- **Series capture.** Configurable key, delay between shots, and a start countdown so you can switch to the target window.
- **Automatic cropping.** Finds the content panel (the slightly lighter area the text sits on) by colour. Or give a fixed `WxH+X+Y` crop instead.
- **OCR with Tesseract.** Persian + English, with a correction pass for a known Tesseract failure mode (see [How OCR works](#how-ocr-works)).
- **Wayland and X11.** `grim` + `wtype` on Wayland; `maim`/`scrot`/`import` + `xdotool` on X11.
- **Dependency-light.** The app itself is a single Python file using only the standard library (`curses`). Pillow and Tesseract are used for auto-crop and OCR.

## Quick start

```bash
git clone https://github.com/<your-user>/shotcrop.git
cd shotcrop
./install.sh        # installs dependencies, OCR models, and the `shotcrop` command
shotcrop
```

You can also run it straight from the repo with `python3 shotcrop.py`, once the [requirements](#requirements) are installed.

### What the installer does

`install.sh` is safe to re-run. It:

1. Detects your package manager (apt, pacman, dnf or zypper) and installs Python 3, Pillow, ImageMagick, Tesseract, curl, and the screenshot/key tools for your display server. Only this step needs root; it uses `sudo`.
2. Downloads the high-accuracy Persian and English models ([`tessdata_best`](https://github.com/tesseract-ocr/tessdata_best)) into `~/.local/share/shotcrop/tessdata` and points shotcrop at them. A tessdata folder you already configured is never overwritten.
3. Copies `shotcrop.py` to `~/.local/bin/shotcrop`.
4. Verifies every requirement and prints a ✓ or ✗ for each.

| Option | Effect |
| --- | --- |
| `-y`, `--yes` | Don't ask for confirmation |
| `--display wayland\|x11\|both` | Override display-server detection |
| `--no-packages` | Skip system packages |
| `--no-models` | Skip the model download; use your distro's language packages instead |
| `--force-models` | Re-download the OCR models |

If `~/.local/bin` isn't on your `PATH`, the installer tells you what to add to your shell profile.

## Using it

```
  shotcrop - screenshot series + crop + OCR
  Up/Down move | Enter edit/toggle | q quit

  Workspace folder                     ~/workspace
  Number of shots                      5
  Delay between shots (s)              2
  Countdown before start (s)           5
  Key to press between shots           Left
  Crop after capture                   yes
  Crop mode (Enter toggles)            auto
  Auto: colour tolerance 0-255         4
  Auto: shrink edges by (px)           0
  Auto: panel colour #rrggbb
  Manual: crop WxH+X+Y                 1300x800+110+200
  Cropped subfolder                    cropped
  OCR text after capture               yes
  OCR languages (e.g. fas+eng)         fas+eng
  OCR layout mode (psm; 3=auto)        3
  OCR tessdata folder (blank=system)

  [ Run ]
```

| Key | Action |
| --- | --- |
| ↑ / ↓ (or `k` / `j`, `Tab`) | Move between fields |
| `Enter` | Edit a text field, toggle a yes/no or choice field, or press **Run** |
| `Enter` / `Esc` while editing | Accept / cancel. `Ctrl-U` clears the field |
| `q` | Quit (from the form) |
| `Ctrl-C` | Abort a run in progress |

**A typical run:** open the book or document in your reader, start `shotcrop`, choose **Run**, then switch to the reader window during the countdown. shotcrop does the rest and shows progress as it goes. When it finishes, press any key to return to the form.

The form needs a terminal about 24 rows tall.

### Settings

| Field | Default | What it does |
| --- | --- | --- |
| Workspace folder | `~/workspace` | Where screenshots and text are saved |
| Number of shots | `5` | How many screenshots to take |
| Delay between shots (s) | `2` | Wait after pressing the key, so the page can finish turning |
| Countdown before start (s) | `5` | Time to switch to the window you want to capture |
| Key to press between shots | `Left` | Key sent between screenshots (names as `xdotool` knows them: `Left`, `Right`, `space`, ...) |
| Crop after capture | `yes` | Crop the screenshots |
| Crop mode | `auto` | `auto` detects the panel; `manual` uses the geometry below. `Enter` toggles |
| Auto: colour tolerance | `4` | How close (0-255) a pixel must be to the panel colour to count as panel |
| Auto: shrink edges by (px) | `0` | Trim this many pixels inside the detected edge |
| Auto: panel colour | *(blank)* | Force the panel colour as `#rrggbb`; blank means the most common colour in the shot |
| Manual: crop `WxH+X+Y` | `1300x800+110+200` | Fixed crop rectangle, ImageMagick geometry style |
| Cropped subfolder | `cropped` | Folder (inside the workspace) for cropped images |
| OCR text after capture | `yes` | Run OCR and write a text file |
| OCR languages | `fas+eng` | Tesseract language codes joined with `+` |
| OCR layout mode (psm) | `3` | Tesseract page-segmentation mode. `3` is automatic; try `6` for a single uniform block of text |
| OCR tessdata folder | *(blank)* | Folder holding `.traineddata` files; blank means the system default. The installer sets this |

Settings are saved to `~/.config/shotcrop.json` when you press **Run**. Delete that file to reset everything.

### Output

```
<workspace>/
├── shot_20261205-102233_001.png      original screenshots
├── shot_20261205-102233_002.png
├── ocr_20261205-102233.txt           OCR text, one "[page N]" section per screenshot
└── cropped/
    ├── shot_20261205-102233_001.png  cropped images (what OCR reads)
    └── shot_20261205-102233_002.png
```

The OCR file is written after every page, so an aborted run keeps what was already done.

## How auto-crop works

Screenshots of a reader or document viewer usually contain a large, flat-coloured text panel, often only slightly lighter than the page around it. shotcrop:

1. Takes the most common colour in the **first** screenshot (or the colour you specify).
2. Marks every pixel within the tolerance of that colour.
3. Finds the rows and columns that are mostly that colour. Their extent is the crop rectangle.
4. Applies that one rectangle to **all** shots, so every cropped image has the same size.

Tuning: if the crop is too large and swallows the surrounding page, **lower the tolerance**. If it's too small or ragged, **raise it** (try 8-12). If the panel isn't the most common colour in your screenshots, set **panel colour** explicitly.

## How OCR works

shotcrop runs [Tesseract](https://github.com/tesseract-ocr/tesseract) on the cropped images. Two things are worth knowing:

- **`fas` alone can't read English.** Its model contains no Latin letters.
- **`fas+eng` can garble Persian.** On pure-Persian pages Tesseract sometimes turns blurry Persian words into random Latin letters.

So shotcrop does a hybrid pass. It reads the page once with all languages. Then, for any mostly-Persian line that contains low-confidence Latin words, it re-reads just that line using the first language alone. Genuine English in English or mixed lines is left untouched. Persian lines also get Persian punctuation (`،` `؛` `؟`) instead of Latin `,` `;` `?`. The log shows how many lines were re-read per page. This pass needs Pillow.

Notes:

- The high-accuracy `tessdata_best` models (what the installer fetches) noticeably outperform the smaller packaged models on Persian.
- Expect roughly 2-5 seconds per page, depending on language settings.
- OCR is good, not perfect. Occasional stray punctuation and diacritics remain, so proofread anything important.
- The progress log shows character counts rather than the text itself, because terminals render right-to-left text poorly.

## Requirements

| Needed for | Tool | Notes |
| --- | --- | --- |
| The app | Python 3 | Uses `curses` from the standard library |
| Auto-crop, OCR correction | Pillow | `pip install pillow` or your distro's `python3-pil` |
| Cropping | ImageMagick | `magick` (v7) or `convert` (v6) |
| OCR | Tesseract + language data | `fas` and `eng` by default |
| Screenshots | `grim` (Wayland) or `maim` / `scrot` / `import` (X11) | |
| Key presses | `wtype` (Wayland) or `xdotool` (X11) | |

`install.sh` handles all of this. To install by hand:

```bash
# Debian / Ubuntu
sudo apt install python3 python3-pil imagemagick tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng
sudo apt install grim wtype         # Wayland
sudo apt install maim xdotool       # X11

# Arch
sudo pacman -S python python-pillow imagemagick tesseract tesseract-data-fas tesseract-data-eng
sudo pacman -S grim wtype           # Wayland
sudo pacman -S maim xdotool         # X11

# Fedora
sudo dnf install python3 python3-pillow ImageMagick tesseract tesseract-langpack-fas tesseract-langpack-eng
sudo dnf install grim wtype         # Wayland
sudo dnf install maim xdotool       # X11
```

For the best Persian accuracy, download the `tessdata_best` models and set **OCR tessdata folder** to where you put them:

```bash
mkdir -p ~/tessdata && cd ~/tessdata
curl -LO https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/fas.traineddata
curl -LO https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/eng.traineddata
```

### Platform notes

- **GNOME on Wayland is not supported.** `grim` and `wtype` rely on protocols GNOME's compositor doesn't provide, so screenshots and key presses won't work there. Use an X11 session or a wlroots-based compositor (Sway, Hyprland, and similar).
- The installer's package names for Arch, Fedora and openSUSE are less tested than the Debian/Ubuntu ones. If one is wrong, the installer warns and carries on.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Crop is too big (includes the page background) | Lower **colour tolerance** (e.g. 2), or set **panel colour** |
| Crop is too small or ragged | Raise **colour tolerance** (e.g. 8-12) |
| Auto-crop picks the wrong area | The panel probably isn't the most common colour. Set **panel colour** to its `#rrggbb` |
| Pages don't turn | Make sure the right window is focused when the countdown ends, and check the **key** name. On Wayland, `wtype` needs a compositor that supports virtual keyboards |
| `OCR language data missing` | Run `./install.sh`, or put the `.traineddata` files in your tessdata folder and set it in the form |
| Stray Latin letters in Persian text | Use `fas+eng` with Pillow installed (enables the correction pass), and prefer the `tessdata_best` models |
| `auto-crop needs Pillow` | Install Pillow, or switch **Crop mode** to `manual` |
| Form looks cut off | Enlarge the terminal (about 24 rows) |

## Development

```bash
python3 -m unittest discover -s tests -v    # needs Pillow; no screen or Tesseract required
shellcheck install.sh
```

```
shotcrop/
├── shotcrop.py              the whole app (single file, standard library + optional Pillow)
├── install.sh               dependency + model installer
├── tests/test_shotcrop.py   unit tests: panel detection, validation, OCR helpers
├── .github/workflows/ci.yml runs the tests and shellcheck on every push
├── LICENSE
└── README.md
```

## License

GPL 2.0. See [LICENSE](LICENSE). 
