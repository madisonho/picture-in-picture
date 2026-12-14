<div align="center">

# picture-in-picture

Turn a folder of photos into the trending picture-in-picture photo recap, with Claude Code and ffmpeg.

[![License: MIT](https://img.shields.io/badge/license-MIT-191919?style=flat-square)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-191919?style=flat-square)](pip-photo-recap/scripts/pip_recap.py)
[![ffmpeg 7.1+](https://img.shields.io/badge/ffmpeg-7.1%2B-191919?style=flat-square)](https://ffmpeg.org/download.html)

**Made by [@madsinmaking](https://www.instagram.com/madsinmaking/) on Instagram →**

<a href="https://www.instagram.com/madsinmaking/"><img src="docs/instagram.svg" height="28" alt="Instagram @madsinmaking"></a>

</div>

![Example: a 2026 recap on film](docs/example.gif)

<sub>Example made with this skill ([full-quality MP4](docs/example.mp4)), with a title added by [`extras/add_title.js`](extras/add_title.js). Photos and edit by [@madsinmaking](https://www.instagram.com/madsinmaking/).</sub>

**The 13 photos that went in, in the order the video shows them:**

![The 13 input photos](docs/example_photos.jpg)

Each photo sits small in a corner of the next one, and the video zooms out through them in quick 0.1-second steps, then loops seamlessly back to the start. It recreates the CapCut edit step by step: base photos with the previous photo in a corner, a timeline of 0.1 s clips, a stepped zoom-out, and a sharp overlay so the corner photo never looks blurry.

## How to make your own

This project is a **Claude Code skill**: a set of instructions plus a script that teaches Claude how to make this edit. You install it once, and from then on you can just ask Claude for the video in plain words.

### Step 1: Install Claude Code

Claude Code is the app that runs the skill. If you don't have it yet, follow the instructions at [claude.com/claude-code](https://claude.com/claude-code).

### Step 2: Install ffmpeg

ffmpeg is the free video tool that actually builds the video. Open the Terminal app and run the command for your computer:

**Mac** (needs [Homebrew](https://brew.sh)):

```bash
brew install ffmpeg
```

**Windows:**

```bash
winget install ffmpeg
```

**Linux:** install `ffmpeg` with your package manager.

Version 7.1 or newer works best; older versions may leave phone photos sideways or fail to open iPhone (HEIC) photos. You also need Python 3, which Macs and Linux usually have already.

### Step 3: Download this project

This makes a `picture-in-picture` folder with everything in it:

```bash
git clone https://github.com/madisonho/picture-in-picture.git
```

No git? Click the green **Code** button at the top of this page, choose **Download ZIP**, and unzip it.

### Step 4: Add the skill to Claude Code

Claude Code looks for skills in a `skills` folder inside your home folder. This copies the skill there, so it works in every Claude Code chat:

**Mac or Linux:**

```bash
mkdir -p ~/.claude/skills && cp -R picture-in-picture/pip-photo-recap ~/.claude/skills/
```

**Windows (PowerShell):**

```powershell
mkdir -Force "$HOME\.claude\skills"; Copy-Item -Recurse picture-in-picture\pip-photo-recap "$HOME\.claude\skills\"
```

### Step 5: Put your photos in a folder

Any folder works, for example `~/Pictures/film`. Use 8–15 photos for a 10-second video.

### Step 6: Ask Claude to make the video

Start a **new** Claude Code chat (a new chat picks up the skill) and type:

```text
make a picture in picture recap video from the photos in ~/Pictures/film
```

Or call the skill directly with its slash command: type `/pip-photo-recap` followed by your photo folder and any details.

```text
/pip-photo-recap ~/Pictures/film
```

Both do the same thing. Plain words work because Claude recognises the request and loads the skill on its own; the slash command makes sure it's used.

Claude looks at every photo, picks an order, makes the video, checks it, and tells you where it saved it. Everything goes in an `outputs` folder inside your photo folder, so here the video is `~/Pictures/film/outputs/film_recap.mp4`.

You can add details in the same message, like `make it 9:16 for tiktok` or `put the beach photo first`. To add a title like "2026 / on film" afterwards, see [Optional: add a title](#optional-add-a-title).

## For agents

If you are making this edit for a user, follow [the skill](pip-photo-recap/SKILL.md). Ask for the photo folder if they haven't given one, and the frame shape only if they say where they'll post it (Reels/TikTok `1080x1920`, feed `1080x1350`). Look at every photo before rendering, alternate shots with and without people, keep corner photos off faces, and save everything in `<photo folder>/outputs/`.

## What it does

- **Corners with a rhythm:** the first zoom-out lands top-right, then sides alternate left and right, top or bottom picked at random. A corner never repeats back to back, and the order never bounces between two corners.
- **A hand-made feel:** each corner photo sits a slightly different 5–10% in from the edges, the zoom curves into its corner, and the steps are deliberately uneven.
- **Always an overlay on screen**, and an **infinite loop**: the last photo zooms out into the first.
- **Tidy output:** the video and a `_work` folder (contact sheet, previews, settings to re-render) go in `outputs/` inside the photo folder.

## Run the script directly

```bash
python3 pip-photo-recap/scripts/pip_recap.py --dir ~/Pictures/film                    # -> ~/Pictures/film/outputs/film_recap.mp4
python3 pip-photo-recap/scripts/pip_recap.py --dir ~/Pictures/film --size 1080x1920 --seed 7
python3 pip-photo-recap/scripts/pip_recap.py --help
```

| Option | What it does |
| --- | --- |
| `--size 1080x1920` | Frame shape (default `auto`: picked from the photos) |
| `--seed N` | A different random layout; the same seed gives the same video |
| `--positions tr,bl,br,...` | Choose the corners yourself (start `tr`, alternate sides) |
| `--clip 0.15 --copies 8` | Slower pacing |
| `--audio song.mp3` | Add music, trimmed and faded |
| `--no-loop` | End on the last photo instead of looping |

See [SKILL.md](pip-photo-recap/SKILL.md) for the full guide and [how-it-works.md](pip-photo-recap/references/how-it-works.md) for the maths.

## Optional: add a title

Many versions of this trend have a small two-part title, like "my 2026 / in pictures", in plain white lowercase sans-serif, split to the left and right edges at mid-height. [`extras/add_title.js`](extras/add_title.js) (macOS) draws one onto a transparent image that ffmpeg lays over the finished video; see the comments at the top of that file.

## License

[MIT](LICENSE). Made by [@madsinmaking](https://www.instagram.com/madsinmaking/). If you post an edit made with this, please tag so that I can see!
