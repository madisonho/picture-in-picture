---
name: pip-photo-recap
description: Turn a set of photos into the trending "picture-in-picture" photo recap video with ffmpeg. Each photo sits small in a corner of the next one, and the video zooms out through them in quick 0.1-second steps, revealing one photo after another. Use this whenever someone wants a photo recap / photo dump video, a "photo inside a photo" or picture-in-picture zoom edit, a zoom-out-through-my-pictures reel or TikTok, or wants to recreate the CapCut picture-in-picture trend from their own photos, even if they don't name the trend or mention ffmpeg.
---

# Picture-in-picture photo recap

## What the edit is

The camera zooms out in small, choppy steps, and photo 1 turns out to be a small picture in a corner of photo 2. When photo 2 is fully revealed, the next zoom carries on and photo 2 shrinks into a corner of photo 3, and so on through the last photo. Each photo gets one beat of about a second.

**The video loops.** After the last photo, one more zoom-out shows it shrinking into a corner of photo 1. The video opens on exactly that view (photo 1 with the last photo in its corner) and ends one step before it. When Instagram or TikTok replays the video, the cut back to the start is just the next zoom step, so it plays as an endless zoom with no visible restart. `--no-loop` gives a plain start and end instead.

**Only one overlay is ever on screen.** Each corner holds just the previous photo, not a stack of every photo before it. When a new zoom begins, the older corner picture is gone. This matches the reference edits; stacked pictures within pictures look cluttered.

It's built in four steps, the same ones as the CapCut tutorial the trend comes from:

1. **Base photos.** Base 2 is photo 2 with photo 1 shrunk to 25% of the frame in a corner. Base 3 is photo 3 with photo 2 (the plain photo, not base 2) in a corner, and so on. For the loop, base 1 is photo 1 with the last photo in a corner. **The corners follow a fixed rhythm:** the first zoom-out always lands top-right, then the corners alternate sides, left (top-left or bottom-left, picked at random), then right (top-right or bottom-right), and so on. So the same corner never comes twice in a row, and the eye bounces left and right across the screen. **No back-and-forth between two corners:** going back to a corner once is fine (bottom-left, top-right, bottom-left), but the next corner then has to be a new one (bottom-right, not top-right again). With the loop, the last corner also differs from the first (top-right). No picture sits exactly in its corner: each zoom-out lands a slightly different 5–10% in from the edges (sideways and up/down picked separately), like the reference edits.
2. **Timeline.** Base 1 opens the video for 0.1 s. Every later base photo becomes 10 clips of 0.1 s each, and so does the loop back onto photo 1, minus its last clip (that clip is the opening frame).
3. **Zoom out.** The zoom is measured from the view where the corner picture exactly fills the frame. Each clip zooms out one step further, and the last clip shows the whole photo. The first clip already sits one step out, so the new photo shows around the edges. The picture doesn't shrink straight into its corner: it starts a little off centre on the side away from the corner, shrinks near the middle first, then glides into the corner on a slightly curved path. The steps are also deliberately uneven (some bigger, some smaller), which gives the zoom its chunky, hand-made feel. The fully zoomed-in view itself is never shown, because it would be the previous photo alone on screen, its own corner picture would blink away, and the overlay would vanish for a moment. **There is always an overlay on screen.** Each clip is a still, so the zoom moves in steps. That stepped look is the trend's style.
4. **Sharpen.** Zooming in enlarges the small corner picture, which turns it soft. On every zoomed-in clip, the sharp original of that photo is laid exactly over the corner picture.

`scripts/pip_recap.py` does all four steps with ffmpeg. Use it rather than writing your own ffmpeg commands. The geometry is the part that's easy to get wrong: the zoom has to land exactly on the corner picture, and the sharp overlay has to line up to the pixel. The script already handles both, and it has been checked on mixed photo sizes, portrait and landscape photos, HEIC files and EXIF-rotated phone photos.

## Requirements

- `ffmpeg` and `ffprobe` on PATH (macOS: `brew install ffmpeg`). Version 7.1 or newer is best, because older builds may not rotate phone photos upright or read HEIC.
- `python3`, standard library only.
- At least 2 photos. 6–12 works best, at about 1 second per photo.

## 1. Settle the inputs

Work these out from the request. Only ask about something that's unclear and would change the result:

- **Which photos, and in what order.** The first photo opens the video and is where the loop lands again, and the others are revealed in turn. Unless the user gave an order or asked for chronological, choose the order yourself for variety (see "Order the photos for variety" below). Then list the files on the command line in that order, because `--dir` just uses filename order.
- **Frame shape.** Every photo is center-cropped to one shape. The corner picture only fills the frame when zoomed in if every photo has the same shape.
  - Reels, TikTok or Stories: `--size 1080x1920`
  - Instagram feed post: `--size 1080x1350`
  - Not stated: leave `--size auto`. It picks 1080x1350 if most photos are portrait, 1620x1080 if most are landscape, otherwise square.
  - Tell the user if the shape crops a lot. For example, landscape photos in a 9:16 reel lose about half their width.
- **Music (optional).** `--audio song.mp3` trims the song to the video and fades it out at the end. Most people add the song in the Instagram or TikTok app instead, which keeps the loop seamless; a fade baked into the file is audible each time the video restarts.

### Order the photos for variety

A recap reads like a montage when every beat looks different from the last. The biggest lever is switching between shots with people and shots without them. Three selfies in a row feel repetitive, and three landscapes in a row lose the personal feel. Filename order rarely does this, because camera rolls come in bursts (all the dinner photos, then all the street photos). So plan the order yourself:

1. **Look at every photo.** Run the script with `--preview`. It renders nothing and writes `outputs/<name>_work/inputs_sheet.jpg` inside the photo folder, a grid showing every photo whole and upright, and prints which file sits in which cell:
   ```bash
   python3 <skill-dir>/scripts/pip_recap.py --dir /path/to/photos --preview
   ```
   Open the sheet and look at it. Read the sheet rather than the photos one by one: it shows them all in one image, and it works for HEIC files the image viewer can't open.
2. **Tag each photo.** People: a person is a main subject, as in selfies, group shots, portraits and candid shots of friends. No people: scenery, streets, buildings, food, drinks, signs and objects. A crowd far off in the background still counts as no people. Note what each one shows too (food, night street, mirror selfie, beach), so near-duplicates can be split up.
3. **Interleave.** Alternate people and no-people as far as the mix allows. When one kind outnumbers the other, spread the smaller group evenly, never bunched together. With 6 people shots and 4 without, for example: P N P N P P N P N P. If every photo is the same kind, alternate the next biggest difference instead (close-up vs wide, indoor vs outdoor, day vs night, food vs place).
4. **Also keep neighbours different within each kind.** Don't put two food shots, two mirror selfies or two shots of the same spot next to each other. Contrast in color, brightness and distance also helps each beat feel new.
5. **Choose the ends deliberately.** Because the video loops, the last photo and photo 1 sit next to each other too: the last photo zooms out into photo 1. So photo 1 counts as the last photo's neighbour for the alternation (with 10 photos, P N P N ... ending N works well when photo 1 is P). Photo 1 is the first thing a viewer sees, so make it a clear, eye-catching shot. With `--no-loop`, the last photo is the final reveal and stays on screen longest, so a strong photo (a good group shot often closes well) belongs there.
6. **Tell the user the order in one line,** such as "group selfie → street at night → portrait → ramen → ...", so they can swap anything before or after the render.

If the user names an order ("chronological", "end on the beach photo"), follow it and use these rules only for whatever is still open.

## 2. Render

```bash
# photos listed in the order you planned:
python3 <skill-dir>/scripts/pip_recap.py /path/to/photos/group.jpg /path/to/photos/street.jpg ... --size 1080x1920
# or, only when filename order is what's wanted:
python3 <skill-dir>/scripts/pip_recap.py --dir /path/to/photos
```

The defaults match the reference edits: one overlay at a time, a corner picture 25% of the frame wide, 10 clips of 0.1 s per photo, corners starting top-right and then alternating left and right, a random 5–10% gap from the edges, a curved zoom path in uneven steps, and a seamless loop. Ten photos make a 10-second video: 10 × 10 = 100 clips (with `--no-loop`, 1 + 9 × 10 = 91 clips, 9.1 s). The script prints each step as it goes, including each picture's corner, its gaps from the edges, and the random seed. It takes about 15–30 seconds for 10 photos.

**Where everything goes.** Everything a run makes goes in an `outputs` folder inside the photo folder the user gave, which the script creates: for photos in `overlay`, the video is `overlay/outputs/overlay_recap.mp4` and its work folder is `overlay/outputs/overlay_recap_work/`. When photos are listed one by one, the photo folder is the folder they share. `-o` with a bare name (`-o tokyo_recap.mp4`) only renames the video, which still goes in `outputs`. Pass `-o` with a full path only if the user asks to save somewhere else. Because the script only reads photos directly inside the folder, `outputs` is never picked up as photos on a later run. Re-running with the same name replaces the earlier video, so use a new `-o` name to keep both.

Outputs, all in `<photo folder>/outputs/`:

- `<name>.mp4`: the video, H.264 MP4 at 30 fps, ready to post
- `<name>_work/base_previews/base_XX.jpg`: each photo fully revealed with its corner picture (base_01 is photo 1 with the last photo in its corner)
- `<name>_work/contact_sheet.jpg`: every clip in a grid, one row per zoom-out
- `<name>_work/recap_plan.json`: the settings and seed, so the same video can be rendered again

## 3. Check it before you hand it over

Open `contact_sheet.jpg` and look at it. It's the quickest way to catch problems. Row 1 is the opening frame: photo 1 with the last photo in its corner. Each later row should start with the previous photo large and the new photo already showing around its edges, and end on the new photo with the previous one small in a corner. The final row is the loop: the last photo zooms out into photo 1 and ends on a copy of the opening frame, which is where the video wraps around. No cell should show a photo alone. Check that:

- **The rows alternate the way you planned:** people, then no people, and so on. Reading down the last column (each finished photo), no two neighbours should look alike, including the last photo and photo 1.
- **No photo is sideways and none shows black bars.**
- **The corner picture doesn't cover anything important** (a face, the main subject) in the photo it sits on. The contact sheet is too small to judge faces, so open the people shots in `base_previews/base_XX.jpg` for this. The picture covers 25% of the width and 25% of the height and sits 5–10% in from the edges, so a top-corner picture can reach 35% of the way down the frame. That's often where heads are in group shots and close-ups. The script prints each picture's corner and gaps. The side of each corner is fixed (photo 2 top-right, then left, right, left...), so the only free choice is top or bottom on that side. If a picture covers something, set the corners yourself with `--positions`: one per photo after the first, in order, then one more for where the last photo sits on photo 1 (10 corners for 10 photos). The list must start with `tr`, alternate sides (`tr,bl,br,tl,...`), never bounce between the same two corners (after `bl,br,bl` the next must be `tr`, not `br`), and, when looping, not end on `tr`; the bounce and end rules count the wrap back to the start too. The script refuses anything else and says why. Usually swapping top for bottom on the same side clears the face. Photo 2 always gets top-right, so if photo 2 has a face there, move a different photo into second place in the order. Check `base_01.jpg` too, since photo 1 carries a corner picture as well. If the corner is right but the picture sits a little too far in, keep `--positions` and try another `--seed` (with `--positions` set, the seed only changes the gaps and the zoom paths), or narrow the range with `--margin 0.04,0.07`.
- **The duration** printed by the script equals photos × copies × clip seconds, plus `--hold` once per photo (with `--no-loop`: (1 + (photos − 1) × copies) × clip, plus the holds and `--end-hold`).

## 4. Deliver

Give the user the video path and the order you chose. Mention the base photos too. To re-render later with the same layout (for "the same but with music"), pass the same `--seed`, which sets the random top/bottom choices, the edge gaps and the zoom paths, plus the same `--positions` list if you set the corners yourself. Both are saved in `recap_plan.json`. Offer the tweaks below.

## Tweaks

| The user wants… | Flag |
|---|---|
| a bigger or smaller corner picture | `--inset 0.2` (default 0.25; smaller means a deeper zoom) |
| every earlier photo stacked inside the corner picture (the original CapCut tutorial's look) | `--nested` |
| a plain start and end instead of a loop (e.g. for a slideshow or a video that's part of a longer edit) | `--no-loop` |
| a beat of rest on each photo once it's revealed | `--hold 0.3` (extra seconds per photo; keeps the loop) |
| the picture tucked tighter into its corner | `--margin 0.02,0.05` (a narrower random range) or `--margin 0.03` (the same fixed gap for every picture). Default `0.05,0.10`: each picture's sideways and up/down gap picked at random, as fractions of the frame width and height |
| a white photo-print border on each corner picture | `--border 8 --border-color white` |
| slower or faster pacing | `--clip 0.15` (seconds per clip) or `--copies 8` (clips per photo) |
| a smooth zoom instead of choppy steps | `--copies 30 --clip 0.0333` (a new still every frame) |
| a zoom that eases out instead of moving at constant speed | `--ease out` |
| linger on the first photo | `--first-hold 0.6` (a longer opening beat; with the loop, that frame also follows the last photo) |
| linger on the last photo | `--end-hold 1.0`, with `--no-loop` only (a pause at the end would break the loop) |
| different top/bottom picks, gaps and zoom paths, same everything else | `--seed <another number>` |
| exact corners | `--positions tr,bl,br,tl,...` (must start `tr`, alternate sides and not bounce between two corners; `--corners` is another name for it) |
| each zoom shrinking straight into its corner, no curve | `--path straight` |
| steadier zoom steps, or even chunkier | `--chunk 0.15`, or `--chunk 0.6` (default 0.35; 0 = perfectly even steps) |
| this reel's pacing: ~0.15 s steps, 8 per photo, a short rest on each photo | `--clip 0.15 --copies 8 --hold 0.15` |
| to see what step 4 fixes | `--no-sharpen` (comparison only) |

## Going beyond the script

For a variant the flags don't cover, read `references/how-it-works.md` before you edit the script or write new ffmpeg. Examples are adding a film grain or a title, using a different corner layout, or continuous motion between photos. It explains the zoom geometry (why the zoom centers on a fixed point and not on the corner picture's center) and gives the ffmpeg command behind each step. For simple finishing touches such as grain or a light leak, run a second ffmpeg pass over the finished MP4 instead of editing the script.

## Troubleshooting

- **A photo comes out sideways.** The ffmpeg build is older than 7.1 and ignores EXIF rotation. On macOS, rotate a copy of the file with `sips -r 90 photo.jpg --out fixed.jpg` (use -90 or 180 as needed), or update ffmpeg.
- **A HEIC file fails or comes out as a 512px square.** The script already falls back to `sips` on macOS. Elsewhere, convert it to JPEG first.
- **The script prints "only WxH; it will be upscaled".** That photo is smaller than the frame, so it will look soft. Tell the user, and suggest a smaller `--size` or a higher-resolution copy of the photo.
- **ffmpeg reports an error.** The script prints the exact failing command. Run that command alone to see the full message.
