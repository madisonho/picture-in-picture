#!/usr/bin/env python3
"""Picture-in-picture photo recap edit ("zoom out from one photo into the next"), built with ffmpeg.

The four stages mirror the CapCut tutorial this edit comes from:

  1. Base photos  - each photo gets the previous photo overlaid, small, in a corner. The
                    corners alternate sides: top-right first, then a left corner, then a right
                    one, and so on, each a slightly different distance in from its edges.
                    Only one overlay: the inset is the plain previous photo, so when the next
                    zoom starts the older inset is gone. (--nested puts the whole previous
                    composite in the corner instead, so every earlier photo stays nested.)
  2. Timeline     - every base photo after the first becomes COPIES clips of CLIP seconds.
  3. Zoom out     - each clip zooms out a little more, in uneven steps, until the whole photo
                    shows. By default the inset starts just off centre (on the side away from
                    its corner) and glides into the corner on a slightly curved path, instead
                    of shrinking straight into it.
  4. Sharpen      - on zoomed-in clips the baked-in inset is enlarged and goes soft, so the
                    sharp original is laid exactly over it.

By default the edit loops: after the last photo, one more zoom-out puts the last photo in a
corner of photo 1. The video opens on that view of photo 1 and ends one step before it, so
when Instagram or TikTok replays it the cut back to the start is just the next zoom step.

Only the Python standard library and ffmpeg/ffprobe are needed.

    python3 pip_recap.py photo1.jpg photo2.jpg ... -o recap.mp4
    python3 pip_recap.py --dir ~/Pictures/tokyo -o recap.mp4 --size 1080x1920 --audio song.mp3

Photo order matters: photo 1 opens the video and is where the loop lands again; each later
photo is revealed in turn.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff", ".bmp"}
# Where an inset can sit: the four corners.
SPOTS = ("tl", "tr", "bl", "br")
SPOT_NAMES = {"tl": "top-left", "tr": "top-right", "bl": "bottom-left", "br": "bottom-right"}
SPOT_ALIASES: dict = {}


# ---------------------------------------------------------------- ffmpeg helpers

def ff(*args: str, single_thread: bool = True) -> None:
    """Run ffmpeg quietly; raise with its error output if it fails.

    Still-image jobs run many at once from a thread pool, so each ffmpeg is held to one
    thread; letting every process spin up its own thread pool oversubscribes the CPU badly."""
    threads = ["-threads", "1", "-filter_threads", "1"] if single_thread else []
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *threads, *args]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n  " + " ".join(cmd) + "\n" + res.stderr.strip())


def probe_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True).stdout.strip().splitlines()[0]
    w, h = out.split(",")[:2]
    return int(w), int(h)


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def png_args() -> list[str]:
    # Fast, lossless intermediates.
    return ["-frames:v", "1", "-compression_level", "1", "-pix_fmt", "rgb24"]


# ---------------------------------------------------------------- inputs

def natural_key(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def collect_photos(args) -> list[Path]:
    photos: list[Path] = []
    if args.dir:
        d = Path(args.dir).expanduser()
        photos += sorted((p for p in d.iterdir() if p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")),
                         key=natural_key)
    photos += [Path(p).expanduser() for p in args.photos]
    missing = [str(p) for p in photos if not p.is_file()]
    if missing:
        sys.exit("Not found: " + ", ".join(missing))
    if len(photos) < 2:
        sys.exit("Need at least 2 photos (got %d)." % len(photos))
    return photos


def photo_folder(args, photos: list) -> Path:
    """The folder the user gave: --dir, or else the folder the listed photos share."""
    if args.dir:
        return Path(args.dir).expanduser().resolve()
    return Path(os.path.commonpath([str(p.expanduser().resolve().parent) for p in photos]))


def output_path(args, photos: list) -> Path:
    """Everything a run makes goes in an 'outputs' folder inside the photo folder: the video,
    and next to it the <video>_work folder. A bare -o name is put there too; only an -o that
    names a folder of its own is taken as given."""
    src = photo_folder(args, photos)
    if not args.output:
        return src / "outputs" / f"{src.name or 'pip'}_recap.mp4"
    given = Path(args.output).expanduser()
    if given.parent == Path("."):
        return src / "outputs" / given.name
    return given.resolve()


def decode_source(src: Path, dst: Path) -> None:
    """Decode any photo to an upright PNG. ffmpeg 7.1+ applies EXIF rotation and
    assembles HEIC tile grids; on older builds HEIC falls back to macOS `sips`."""
    is_heic = src.suffix.lower() in {".heic", ".heif"}
    try:
        ff("-i", str(src), *png_args(), str(dst))
        if is_heic:
            w, h = probe_size(dst)
            if w <= 512 and h <= 512:  # got a single 512px grid tile, not the photo
                raise RuntimeError("HEIC decoded as a single tile")
    except RuntimeError:
        if is_heic and shutil.which("sips"):
            subprocess.run(["sips", "-s", "format", "png", str(src), "--out", str(dst)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            raise


# ---------------------------------------------------------------- geometry

def even(x: float) -> int:
    return max(2, int(round(x / 2.0)) * 2)


def pick_size(spec: str, sizes: list[tuple[int, int]]) -> tuple[int, int]:
    if spec != "auto":
        m = re.fullmatch(r"(\d+)[x:](\d+)", spec)
        if not m:
            sys.exit("--size must be auto or WIDTHxHEIGHT, e.g. 1080x1920")
        return even(int(m.group(1))), even(int(m.group(2)))
    portrait = sum(1 for w, h in sizes if h > w * 1.05)
    landscape = sum(1 for w, h in sizes if w > h * 1.05)
    if portrait > landscape:
        return 1080, 1350          # 4:5, Instagram feed portrait
    if landscape > portrait:
        return 1620, 1080          # 3:2, the shape of most camera / film photos
    return 1080, 1080


def inset_box(ww: int, hw: int, inset: float, gap_x: float, gap_y: float, spot: str, along: float = 0.5):
    """Inset rectangle (x, y, w, h) inside a ww x hw composite. gap_x / gap_y (fractions of the
    width / height) are how far it sits in from the edges it is near. For a side-middle spot,
    `along` is where its centre sits along that side (0.5 = exactly centred). Width and height
    keep the composite's exact aspect ratio, so zooming into the inset fills the frame exactly."""
    g = math.gcd(ww, hw)
    uw, uh = ww // g, hw // g
    k = max(1, round(inset * g))
    iw, ih = k * uw, k * uh
    mx = min(int(round(gap_x * ww)), ww - iw)
    my = min(int(round(gap_y * hw)), hw - ih)
    row, col = spot[0], spot[1]          # t/m/b, l/m/r
    if spot in ("ml", "mr"):
        row, col = "m", spot[1]
    if col == "l":
        x = mx
    elif col == "r":
        x = ww - mx - iw
    else:
        x = min(max(0, int(round(along * ww - iw / 2))), ww - iw)
    if row == "t":
        y = my
    elif row == "b":
        y = hw - my - ih
    else:
        y = min(max(0, int(round(along * hw - ih / 2))), hw - ih)
    return x, y, iw, ih


def describe_box(spot: str, box, ww: int, hw: int) -> str:
    """'top-left, 8% in from the left, 6% from the top' and so on, for the log."""
    x, y, iw, ih = box
    parts = [SPOT_NAMES[spot]]
    if spot in ("tl", "bl", "ml"):
        parts.append(f"{x / ww:.0%} in from the left")
    elif spot in ("tr", "br", "mr"):
        parts.append(f"{(ww - x - iw) / ww:.0%} in from the right")
    else:
        parts.append(f"centred {(x + iw / 2) / ww:.0%} across")
    if spot in ("tl", "tr", "tm"):
        parts.append(f"{y / hw:.0%} from the top")
    elif spot in ("bl", "br", "bm"):
        parts.append(f"{(hw - y - ih) / hw:.0%} from the bottom")
    else:
        parts.append(f"centred {(y + ih / 2) / hw:.0%} down")
    return ", ".join(parts)


def parse_spots(text: str, flag: str) -> list:
    """'tr,bl,br' -> ['tr', 'bl', 'br']."""
    out = []
    for c in (c.strip().lower() for c in text.split(",") if c.strip()):
        c = SPOT_ALIASES.get(c, c)
        if c not in SPOTS:
            sys.exit(f"{flag} takes tl,tr,bl,br (got {c!r})")
        out.append(c)
    if not out:
        sys.exit(f"{flag} needs at least one spot")
    return out


def ping_pong(corners: list, loop: bool):
    """First place (1-based) where the corners bounce back and forth between the same two,
    like bottom-left, top-right, bottom-left, top-right; or None. Going back to a corner once
    (bottom-left, top-right, bottom-left) is fine, but then the next one has to be new. When
    looping, the sequence is checked around the wrap too, since replay plays it back to back."""
    n = len(corners)
    starts = range(n) if loop and n >= 4 else range(max(0, n - 3))
    for j in starts:
        a, b, c, d = (corners[(j + k) % n] for k in range(4))
        if a == c and b == d:
            return (j + 3) % n + 1
    return None


def pick_corners(rng: random.Random, count: int, loop: bool) -> list:
    """Corners that alternate sides: top-right first, then a random left corner (top or
    bottom), then a random right corner, and so on. Never the same corner twice in a row,
    and never a back-and-forth between two corners (after A, B, A the next can't be B).
    When looping, the same holds across the wrap back to the start."""
    for _ in range(500):
        out: list = []
        for j in range(count):
            if j == 0:
                out.append("tr")
                continue
            side = "l" if j % 2 else "r"
            opts = [f"t{side}", f"b{side}"]
            if j >= 3 and out[-1] == out[-3]:
                opts = [c for c in opts if c != out[-2]]
            if loop and count > 1 and j == count - 1:
                opts = [c for c in opts if c != out[0]]
            if not opts:
                break
            out.append(rng.choice(opts))
        if len(out) == count and not order_problem(out, loop):
            return out
    sys.exit("could not find a corner order that follows the rules for this many photos")


def order_problem(corners: list, loop: bool):
    """Why a corner list breaks the rules (starts top-right, alternates sides, never the same
    corner twice in a row, no back-and-forth between two corners), or None."""
    if corners[0] != "tr":
        return "the first corner has to be tr (top-right)"
    for j in range(1, len(corners)):
        if corners[j][1] == corners[j - 1][1]:
            return (f"corners {j} and {j + 1} ({SPOT_NAMES[corners[j - 1]]}, {SPOT_NAMES[corners[j]]}) are on the "
                    f"same side; they have to alternate right, left, right and so on")
    if loop and len(corners) > 1 and corners[-1] == corners[0]:
        return "the last corner loops back into the first, so it can't be top-right too"
    pp = ping_pong(corners, loop)
    if pp:
        n = len(corners)
        seq = [corners[(pp - 1 - k) % n] for k in (3, 2, 1, 0)]
        return (f"corner {pp} bounces back and forth ({', '.join(SPOT_NAMES[c] for c in seq)}); after going back "
                f"to a corner once, the next one has to be new" + (" (counting the wrap back to the start)" if loop else ""))
    return None


def repeated_corner(corners: list, loop: bool):
    """First pair of back-to-back zoom-outs (1-based) that share a corner, or None."""
    pairs = [(j, j + 1) for j in range(len(corners) - 1)]
    if loop and len(corners) > 1:
        pairs.append((len(corners) - 1, 0))
    for a, b in pairs:
        if corners[a] == corners[b]:
            return a + 1, b + 1
    return None


def parse_gap(text: str) -> tuple:
    """'0.02,0.10' -> (0.02, 0.10); a single number gives a fixed gap."""
    try:
        vals = [float(v) for v in text.split(",")]
    except ValueError:
        vals = []
    if len(vals) == 1:
        vals *= 2
    if len(vals) != 2 or not 0 <= vals[0] <= vals[1] < 0.5:
        sys.exit("--margin takes one number or a range like 0.05,0.10 (fractions of the frame, below 0.5)")
    return vals[0], vals[1]


def zoom_path(rng: random.Random, copies: int, chunk: float) -> dict:
    """Random shape of one zoom-out: uneven step sizes, plus the sweep's start point and lags."""
    steps = [rng.uniform(1 - chunk, 1 + chunk) for _ in range(copies)]
    total = sum(steps)
    done, progress = 0.0, []
    for v in steps:
        done += v
        progress.append(done / total)
    progress[-1] = 1.0
    return {"progress": progress,
            # Curve: the inset's centre on screen starts a little off centre, on the side away
            # from its corner, and travels to the corner. Sideways progress lags behind the
            # shrink (lag_x > 1), so the inset first shrinks near the middle and then glides
            # across; up/down follows its own curve.
            "start_off": rng.uniform(0.06, 0.14), "start_y": 0.5 + rng.uniform(-0.04, 0.04),
            "lag_x": rng.uniform(1.2, 1.9), "lag_y": rng.uniform(0.8, 1.8)}


def view_origin(t: float, z: float, box, ww: int, hw: int, sweep: bool, path: dict) -> tuple:
    """Top-left of the visible window, as fractions of the base photo, when zoomed in z times
    at progress t (0 = inset fills the frame, 1 = whole photo). Always inside the photo."""
    x, y, iw, ih = box
    s = iw / ww
    if not sweep:
        # Zoom about the inset's fixed point, which maps the frame straight onto the inset.
        return x / (1 - s) / ww * (1 - 1 / z), y / (1 - s) / hw * (1 - 1 / z)
    icx, icy = (x + iw / 2) / ww, (y + ih / 2) / hw   # inset centre, as a fraction of the photo
    start_x = 0.5 + path["start_off"] if icx < 0.5 else 0.5 - path["start_off"]
    cx = start_x + (icx - start_x) * t ** path["lag_x"]
    cy = path["start_y"] + (icy - path["start_y"]) * t ** path["lag_y"]
    # Origin that puts the inset centre at (cx, cy) on screen, clamped so no edge shows.
    return (min(max(0.0, icx - cx / z), 1 - 1 / z), min(max(0.0, icy - cy / z), 1 - 1 / z))


def ease(t: float, kind: str) -> float:
    if kind == "out":      # quick start, gentle settle
        return 1 - (1 - t) ** 2
    if kind == "inout":
        return t * t * (3 - 2 * t)
    return t               # linear in log-zoom = constant perceived speed


# ---------------------------------------------------------------- preview (for planning the order)

def preview_sheet(photos: list[Path], work: Path, pool: ThreadPoolExecutor) -> None:
    """One image showing every photo whole and upright, in a grid, so the order can be
    planned (who is in which shot) without opening each full-size or HEIC file."""
    tdir = work / "preview"
    shutil.rmtree(tdir, ignore_errors=True)
    tdir.mkdir(parents=True)
    n, cell, gap = len(photos), 360, 12
    cols = min(5, n)
    rows = math.ceil(n / cols)

    def thumb(i: int) -> None:
        src = tdir / f"src_{i:03d}.png"
        decode_source(photos[i], src)
        ff("-i", str(src), "-vf",
           f"scale={cell}:{cell}:force_original_aspect_ratio=decrease,"
           f"pad={cell + gap}:{cell + gap}:(ow-iw)/2:(oh-ih)/2:color=0x202020",
           *png_args(), str(tdir / f"cell_{i:03d}.png"))
        src.unlink()

    list(pool.map(thumb, range(n)))
    for i in range(n, rows * cols):  # blank cells to complete the grid
        ff("-f", "lavfi", "-i", f"color=c=0x202020:s={cell + gap}x{cell + gap}", *png_args(),
           str(tdir / f"cell_{i:03d}.png"))
    sheet = work / "inputs_sheet.jpg"
    ff("-framerate", "1", "-i", str(tdir / "cell_%03d.png"), "-vf", f"tile={cols}x{rows}",
       "-frames:v", "1", "-q:v", "3", str(sheet))
    shutil.rmtree(tdir, ignore_errors=True)
    print(f"Preview sheet: {sheet}")
    print(f"Grid is {cols} across, read left to right, top to bottom:")
    for r in range(rows):
        names = [photos[i].name for i in range(r * cols, min(n, (r + 1) * cols))]
        print(f"  row {r + 1}: " + " | ".join(names))


# ---------------------------------------------------------------- main pipeline

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photos", nargs="*", help="photos in story order (first = opening photo, last = final reveal)")
    ap.add_argument("--dir", help="folder of photos, used in filename order (before any listed photos)")
    ap.add_argument("-o", "--output",
                    help="output video name, e.g. tokyo_recap.mp4. A bare name is saved in an 'outputs' folder "
                         "inside the photo folder (default: outputs/<photo folder>_recap.mp4). A path with a folder "
                         "in it is used as given")
    ap.add_argument("--size", default="auto",
                    help="WIDTHxHEIGHT, or auto: 1080x1350 mostly-portrait, 1620x1080 mostly-landscape, else 1080x1080")
    ap.add_argument("--inset", type=float, default=0.25,
                    help="inset width (and height) as a fraction of the frame (default 0.25)")
    ap.add_argument("--nested", action="store_true",
                    help="put the whole previous composite in the corner, so every earlier photo stays nested "
                         "(default: only the previous photo, one overlay at a time)")
    ap.add_argument("--margin", default="0.05,0.10",
                    help="how far the inset sits in from its corner's two edges, as a fraction of the frame width "
                         "(sideways) and height (up/down). A range like 0.05,0.10 picks each photo's two gaps at "
                         "random within it, so every zoom-out lands a little differently; one number gives a fixed "
                         "gap (default 0.05,0.10)")
    ap.add_argument("--path", choices=("curve", "straight"), default="curve",
                    help="curve (default): each zoom-out starts with the inset a little off centre, on the side "
                         "away from its corner, and glides into the corner on a slightly curved path. straight: "
                         "the zoom shrinks straight into the corner")
    ap.add_argument("--chunk", type=float, default=0.35,
                    help="how uneven the zoom steps are: each step is 1 +/- this much of an even step "
                         "(default 0.35; 0 = perfectly even)")
    ap.add_argument("--positions", "--corners", dest="corners", default="random",
                    help="random, or a comma list of corners (tl,tr,bl,br): one per photo after the first, in "
                         "order, then (when looping) one more for where the last photo sits on photo 1; cycles if "
                         "short. Random picks top-right first, then alternates left and right sides, choosing top "
                         "or bottom at random. A list must follow the same rule: start with tr, alternate sides, "
                         "and (when looping) not end on tr")
    ap.add_argument("--seed", type=int,
                    help="random seed for the spots, the edge gaps and the zoom paths (printed and saved, so a "
                         "render can be repeated)")
    ap.add_argument("--copies", type=int, default=10, help="zoom-out steps (clips) per photo after the first; the last one is the full reveal")
    ap.add_argument("--clip", type=float, default=0.1, help="seconds per clip (default 0.1)")
    ap.add_argument("--first-hold", type=float, help="seconds on the opening photo (default: one clip)")
    ap.add_argument("--no-loop", action="store_true",
                    help="don't loop: open on photo 1 alone and end on the last photo "
                         "(default: the last photo zooms out into photo 1, so the video loops seamlessly)")
    ap.add_argument("--hold", type=float, default=0.0,
                    help="extra seconds on each photo once it is fully revealed (default 0)")
    ap.add_argument("--end-hold", type=float, default=0.0, help="extra seconds on the final frame (default 0)")
    ap.add_argument("--ease", choices=("linear", "out", "inout"), default="linear", help="zoom-out pacing")
    ap.add_argument("--border", type=float, default=0, help="border around each inset, px at output size")
    ap.add_argument("--border-color", default="white")
    ap.add_argument("--supersample", type=int, default=0,
                    help="build base photos at this multiple of the output size; default: as much as the photos' "
                         "resolution supports, 2 to 4")
    ap.add_argument("--no-sharpen", action="store_true", help="skip step 4 (to compare the blurry version)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--audio", help="music file; trimmed to the video with a short fade-out")
    ap.add_argument("--workdir", help="where intermediates go (default: <video name>_work next to the video, "
                                      "so also in the outputs folder)")
    ap.add_argument("--keep-frames", action="store_true", help="keep the per-clip PNG frames")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) - 1))
    ap.add_argument("--preview", action="store_true",
                    help="don't render; write inputs_sheet.jpg showing every photo upright, to plan the order")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found. Install ffmpeg (macOS: brew install ffmpeg).")
    if args.copies < 2:
        sys.exit("--copies must be at least 2")
    if not 0.1 <= args.inset <= 0.8:
        sys.exit("--inset should be between 0.1 and 0.8")
    if not 0 <= args.chunk < 1:
        sys.exit("--chunk should be from 0 up to (not including) 1")

    t0 = time.time()
    photos = collect_photos(args)
    n = len(photos)
    out = output_path(args, photos)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(args.workdir).expanduser().resolve() if args.workdir else out.with_name(out.stem + "_work")
    pool = ThreadPoolExecutor(max_workers=args.jobs)

    if args.preview:
        preview_sheet(photos, work, pool)
        return
    for sub in ("src", "norm", "bases", "frames"):
        (work / sub).mkdir(parents=True, exist_ok=True)

    # ---- step 0: decode + normalize every photo to the same frame shape
    print(f"Step 0 - preparing {n} photos")
    srcs = [work / "src" / f"src_{i + 1:02d}.png" for i in range(n)]
    list(pool.map(lambda pair: decode_source(*pair), zip(photos, srcs)))
    sizes = [probe_size(p) for p in srcs]
    W, H = pick_size(args.size, sizes)
    if args.supersample > 0:
        ss = args.supersample
    else:
        # Zoomed-in clips show a small part of each photo, so build at the photos' own
        # resolution (median photo, 2x to 4x the output) to keep that part sharp.
        detail = sorted(min(w / W, h / H) for w, h in sizes)[len(sizes) // 2]
        ss = max(2, min(4, int(detail)))
    Ww, Hw = W * ss, H * ss
    print(f"  output {W}x{H}, base photos built at {Ww}x{Hw}")
    for (w, h), p in zip(sizes, photos):
        if w < W or h < H:
            print(f"  note: {p.name} is only {w}x{h}; it will be upscaled and look softer")

    norms = [work / "norm" / f"norm_{i + 1:02d}.png" for i in range(n)]

    def normalize(i: int) -> None:
        # Cover-crop: fill the frame, trim the overflow from the centre.
        ff("-i", str(srcs[i]), "-vf",
           f"scale={Ww}:{Hw}:force_original_aspect_ratio=increase:flags=lanczos,crop={Ww}:{Hw},setsar=1",
           *png_args(), str(norms[i]))

    list(pool.map(normalize, range(n)))

    # ---- step 1: base photos (each photo with the previous one in a corner)
    # One zoom segment per transition. With the loop there is one more: the last photo
    # shrinks into a corner of photo 1, and the video wraps around to where it started.
    loop = not args.no_loop
    n_segs = n if loop else n - 1
    seed = args.seed if args.seed is not None else random.randrange(1_000_000)
    sweep = args.path == "curve"
    random_corners = args.corners == "random"
    if random_corners:
        corners = pick_corners(random.Random(seed), n_segs, loop)
    else:
        given = parse_spots(args.corners, "--positions")
        corners = [given[i % len(given)] for i in range(n_segs)]
        problem = order_problem(corners, loop)
        if problem:
            sys.exit(f"--positions: {problem}.")
    # How far each corner picture sits in from its two edges: its own random pick, sideways
    # and up/down separately, so the pictures don't all line up on the same grid.
    gap_lo, gap_hi = parse_gap(args.margin)
    gap_rng = random.Random(seed * 2 + 1)  # separate stream: changing --corners keeps the gaps
    gaps = [(gap_rng.uniform(gap_lo, gap_hi), gap_rng.uniform(gap_lo, gap_hi)) for _ in range(n_segs)]
    alongs = [0.5] * n_segs  # only used by side-middle spots, which this edit doesn't use
    border_w = int(round(args.border * ss))
    bases = [work / "bases" / f"base_{i + 1:02d}.png" for i in range(n)]
    # What goes in a corner: the plain previous photo (one overlay at a time), or with
    # --nested the previous base photo, which already holds every earlier photo.
    inner = bases if args.nested else norms
    shutil.copyfile(norms[0], bases[0])  # base 1 is just photo 1
    segs = []
    for j in range(n_segs):
        k = (j + 1) % n  # photo that receives the inset (0 = photo 1, for the loop-back)
        segs.append({"k": k, "prev": j, "corner": corners[j],
                     "base": bases[k] if k else work / "bases" / "base_01_loop.png",
                     "gap": gaps[j], "inset": inner[j],
                     "box": inset_box(Ww, Hw, args.inset, gaps[j][0], gaps[j][1], corners[j], alongs[j])})

    print(f"Step 1 - base photos ({'top-right first, then alternating left and right corners' if random_corners else 'corners set with --positions'}; "
          f"{'random' if gap_lo < gap_hi else 'fixed'} gaps from the edges; seed {seed})")
    print(f"  base 01: {photos[0].name}" + ("  (opens the video with the last photo in its corner)" if loop else ""))
    for sg in segs:  # in order: with --nested each base needs the one before it
        x, y, iw, ih = sg["box"]
        if border_w > 0:
            ins = (f"[1:v]scale={iw - 2 * border_w}:{ih - 2 * border_w}:flags=lanczos,"
                   f"pad={iw}:{ih}:{border_w}:{border_w}:color={args.border_color}[ins]")
        else:
            ins = f"[1:v]scale={iw}:{ih}:flags=lanczos[ins]"
        ff("-i", str(norms[sg["k"]]), "-i", str(sg["inset"]), "-filter_complex",
           f"{ins};[0:v][ins]overlay={x}:{y}:format=rgb",
           *png_args(), str(sg["base"]))
        what = f"base {sg['prev'] + 1:02d}" if args.nested else photos[sg["prev"]].name
        label = "base 01 (loop back)" if sg["k"] == 0 else f"base {sg['k'] + 1:02d}"
        print(f"  {label}: {photos[sg['k']].name} + {what} at {describe_box(sg['corner'], sg['box'], Ww, Hw)}")

    # Previews of each photo as it looks fully revealed, for the user.
    previews = work / "base_previews"
    previews.mkdir(exist_ok=True)
    shown = [segs[-1]["base"] if loop else bases[0]] + bases[1:]
    list(pool.map(lambda i: ff("-i", str(shown[i]), "-vf", f"scale={W}:{H}:flags=lanczos",
                               "-frames:v", "1", "-q:v", "2", str(previews / f"base_{i + 1:02d}.jpg")), range(n)))

    # ---- steps 2-4: timeline of clips, zoom levels, sharpening overlay
    hold_note = f", holding each finished photo {args.hold}s longer" if args.hold > 0 else ""
    if loop:
        print(f"Step 2 - timeline: opens on photo 1, then {n_segs} zoom-outs of {args.copies} clips x {args.clip}s; "
              f"the last one lands back on photo 1, so the video loops{hold_note}")
    else:
        print(f"Step 2 - timeline: photo 1 once, then {args.copies} clips x {args.clip}s for each of the other "
              f"{n - 1}{hold_note}")
    zmax = Ww / segs[0]["box"][2]  # zoom at which the inset fills the frame (same for every base)
    jobs = []      # (frame_path, kind, data)
    timeline = []  # (frame_path, seconds)
    frame_no = 0
    sharpened = 0

    def new_frame() -> Path:
        nonlocal frame_no
        frame_no += 1
        return work / "frames" / f"frame_{frame_no:05d}.png"

    # Opening frame: photo 1 alone, or with the loop photo 1 fully revealed with the last
    # photo in its corner, which is exactly where the final zoom-out lands.
    f = new_frame()
    jobs.append((f, "plain", segs[-1]["base"] if loop else bases[0]))
    opening = args.first_hold if args.first_hold is not None else args.clip + (args.hold if loop else 0)
    timeline.append((f, opening))

    path_rng = random.Random(seed * 3 + 2)  # its own stream: the zoom paths don't move the spots
    for si, sg in enumerate(segs):
        # Uneven ("chunky") steps, and for the sweep its start point and curve.
        path = sg["path"] = zoom_path(path_rng, args.copies, args.chunk)
        loop_back = loop and si == n_segs - 1
        for i in range(args.copies):
            last = i == args.copies - 1
            if last and loop_back:
                break  # its full reveal is the opening frame: the video wraps around to it
            # The fully zoomed-in view (inset filling the frame) is never shown: it would be
            # the previous photo alone, so its own corner picture would blink away before the
            # new photo appears. The first clip is already one (uneven) step out.
            t = ease(path["progress"][i], args.ease)
            z = zmax ** (1 - t)
            ox_n, oy_n = view_origin(t, z, sg["box"], Ww, Hw, sweep, path)
            f = new_frame()
            timeline.append((f, args.clip + (args.hold if last else 0)))
            if last:
                jobs.append((f, "plain", sg["base"]))
            else:
                jobs.append((f, "zoom", (si, z, ox_n * Ww, oy_n * Hw, not args.no_sharpen)))
                sharpened += 0 if args.no_sharpen else 1
    how = ("gliding into each corner on a curved path" if sweep else "straight into each corner")
    print(f"Step 3 - zoom out in {args.copies} {'uneven' if args.chunk > 0 else 'even'} steps per photo, "
          f"{how} ({args.ease} pacing); the {zmax:.1f}x view where the previous photo would sit alone is skipped")

    def render(job) -> None:
        path, kind, data = job
        if kind == "plain":
            ff("-i", str(data), "-vf", f"scale={W}:{H}:flags=lanczos", *png_args(), str(path))
            return
        si, z, wx, wy, sharpen = data
        sg = segs[si]
        # Work in output pixels: scale the base photo up by z, then crop the W x H window whose
        # top-left is the view's origin (wx, wy in base-photo pixels) scaled the same way.
        f = z / ss                       # work-res pixels -> zoomed output pixels
        sw, sh = int(round(Ww * f)), int(round(Hw * f))
        ox = min(max(0, int(round(wx * f))), sw - W)
        oy = min(max(0, int(round(wy * f))), sh - H)
        chain = f"[0:v]scale={sw}:{sh}:flags=lanczos,crop={W}:{H}:{ox}:{oy}[bg]"
        if not sharpen:
            ff("-i", str(sg["base"]), "-filter_complex", chain, "-map", "[bg]", *png_args(), str(path))
            return
        # Step 4: lay the sharp original of the inset exactly over its enlarged copy.
        x, y, iw, ih = sg["box"]
        ow, oh = int(round(iw * f)), int(round(ih * f))
        ovx, ovy = int(round(x * f)) - ox, int(round(y * f)) - oy
        if border_w > 0:  # keep the border, sharpen only the picture inside it
            b = int(round(border_w * f))
            ow, oh, ovx, ovy = ow - 2 * b, oh - 2 * b, ovx + b, ovy + b
        ff("-i", str(sg["base"]), "-i", str(sg["inset"]), "-filter_complex",
           f"{chain};[1:v]scale={ow}:{oh}:flags=lanczos[ov];[bg][ov]overlay={ovx}:{ovy}:format=rgb",
           *png_args(), str(path))

    list(pool.map(render, jobs))
    print(f"Step 4 - sharpened {sharpened} zoomed-in clips with the original photo"
          if sharpened else "Step 4 - skipped (--no-sharpen)")

    # ---- assemble the video
    if args.end_hold > 0:
        if loop:
            print("  note: --end-hold is ignored while looping (a pause there would break the loop); "
                  "use --no-loop, or --hold for a pause on every photo")
        else:
            timeline[-1] = (timeline[-1][0], timeline[-1][1] + args.end_hold)
    concat = work / "timeline.txt"

    def quoted(p: Path) -> str:  # concat-demuxer quoting, so folders like "Mia's photos" work
        return "'" + p.as_posix().replace("'", "'\\''") + "'"

    with concat.open("w") as fh:
        for path, secs in timeline:
            frames = max(1, round(secs * args.fps))
            fh.write(f"file {quoted(path)}\nduration {frames / args.fps:.6f}\n")
        fh.write(f"file {quoted(timeline[-1][0])}\n")  # concat demuxer needs the last file twice
    total = sum(max(1, round(s * args.fps)) for _, s in timeline) / args.fps

    cmd = ["-f", "concat", "-safe", "0", "-i", str(concat)]
    if args.audio:
        cmd += ["-i", str(Path(args.audio).expanduser())]
    cmd += ["-vf", f"fps={args.fps},format=yuv420p", "-map", "0:v",
            "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-movflags", "+faststart", "-t", f"{total:.3f}"]
    if args.audio:
        fade = min(0.5, total / 4)
        cmd += ["-map", "1:a", "-af", f"afade=t=out:st={total - fade:.3f}:d={fade:.3f}", "-c:a", "aac", "-b:a", "192k"]
    ff(*cmd, str(out), single_thread=False)

    # ---- contact sheet: one row per zoom-out, one column per clip. With the loop, the last
    # row ends on the opening frame again, to show where the video wraps around.
    sheet_dir = work / "sheet"
    shutil.rmtree(sheet_dir, ignore_errors=True)
    sheet_dir.mkdir()
    thumb_w = 200
    thumb_h = even(thumb_w * H / W)
    blank = sheet_dir / "blank.png"
    ff("-f", "lavfi", "-i", f"color=c=0x202020:s={W}x{H}", *png_args(), str(blank))
    cells = ([timeline[0][0]] + [blank] * (args.copies - 1) + [p for p, _ in timeline[1:]]
             + ([timeline[0][0]] if loop else []))
    for idx, p in enumerate(cells):
        shutil.copyfile(p, sheet_dir / f"cell_{idx:05d}.png")
    sheet = work / "contact_sheet.jpg"
    ff("-framerate", "1", "-i", str(sheet_dir / "cell_%05d.png"), "-vf",
       f"scale={thumb_w}:{thumb_h},pad={thumb_w + 6}:{thumb_h + 6}:3:3:color=black,"
       f"tile={args.copies}x{len(cells) // args.copies}",
       "-frames:v", "1", "-q:v", "3", str(sheet))
    shutil.rmtree(sheet_dir, ignore_errors=True)

    if not args.keep_frames:
        shutil.rmtree(work / "frames", ignore_errors=True)
    shutil.rmtree(work / "src", ignore_errors=True)
    shutil.rmtree(work / "norm", ignore_errors=True)

    plan = {
        "photos": [str(p) for p in photos], "output": str(out), "size": [W, H], "seed": seed,
        "loop": loop,
        "positions": {f"photo {sg['k'] + 1:02d}": describe_box(sg["corner"], sg["box"], Ww, Hw) for sg in segs},
        "positions_flag": ",".join(corners), "positions_random": random_corners,
        "path": args.path, "chunk": args.chunk,
        "zoom_paths": {f"photo {sg['k'] + 1:02d}": {k: ([round(v, 4) for v in val] if isinstance(val, list)
                                                         else round(val, 3)) for k, val in sg["path"].items()}
                       for sg in segs},
        "edge_gaps": {f"photo {sg['k'] + 1:02d}": {"sideways": round(sg["gap"][0], 4), "up_down": round(sg["gap"][1], 4)}
                      for sg in segs},
        "margin": args.margin, "inset": args.inset, "nested": args.nested,
        "copies": args.copies, "clip_seconds": args.clip, "hold_seconds": args.hold,
        "supersample": ss, "zoom_max": round(zmax, 4),
        "duration_seconds": round(total, 3), "fps": args.fps, "clips": len(timeline),
    }
    (work / "recap_plan.json").write_text(json.dumps(plan, indent=2))
    pool.shutdown()

    print("\nDone in %.0fs" % (time.time() - t0))
    print(f"  video:          {out}  ({total:.2f}s, {len(timeline)} clips, {W}x{H} @ {args.fps}fps)")
    print(f"  contact sheet:  {sheet}")
    print(f"  base photos:    {previews}")
    print(f"  plan (seed etc):{work / 'recap_plan.json'}")


if __name__ == "__main__":
    main()
