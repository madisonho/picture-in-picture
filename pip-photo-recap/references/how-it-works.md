# How the picture-in-picture recap is built

Read this when you need a variant that `pip_recap.py`'s flags don't cover. It describes the geometry and the ffmpeg command behind each step, so you can change one step without breaking the others.

Notation: the output frame is `W x H`. Base photos are built at `ss` times that size, written `Ww x Hw`. By default `ss` is as much as the median photo's resolution supports, between 2 and 4 (`--supersample` overrides it). The inset (the corner picture) is `iw x ih` at `(x, y)`, measured in base-photo pixels. `s = iw / Ww` is the inset's scale (`--inset`, default 0.25, so the zoom runs from 4× to 1×). `norm_k` is photo k after step 0, and `base_k` is photo k with its inset. There are `n` photos.

## Step 0: one shape for every photo

```bash
ffmpeg -i photo.jpg -vf "scale=Ww:Hw:force_original_aspect_ratio=increase:flags=lanczos,crop=Ww:Hw" norm.png
```

This is a cover crop: fill the frame, then trim the overflow from the center. Every photo has to end up the same shape. The inset is a scaled-down base photo, so it only fills the frame exactly when zoomed in if it has the frame's aspect ratio. Fitting with black bars would break the illusion.

The script decodes each photo to PNG first. ffmpeg 7.1+ applies EXIF rotation and assembles HEIC tile grids during that decode.

## Step 1: base photos

```bash
# base_1 = norm_1. The inset is the plain previous photo: INNER = norm_{k-1}
# (with --nested, INNER = base_{k-1}, which already holds every earlier photo)
ffmpeg -i norm_k.png -i INNER.png -filter_complex \
  "[1:v]scale=iw_:ih_:flags=lanczos[ins];[0:v][ins]overlay=x:y:format=rgb" base_k.png
```

- **One overlay at a time is the default,** because the reference edits work that way. Each corner holds only the previous photo, so once photo k+1's zoom starts, photo k's own inset is gone. Only one small picture is ever on screen.
- **The loop adds one more base,** `base_1_loop` = `norm_1` with `norm_n` in it (its own corner, the n-th entry of `--positions`). It is zoomed out of like any other base, and its full view opens the video. Without `--no-loop` there are n zoom segments, the last landing on photo 1; with it, n−1. With `--nested`, the loop-back inset is `base_n` (the whole stack), but photo 2's inset is still plain `norm_1`, so the stack resets at that one seam; a truly endless nest would need infinite recursion. `--nested` switches to the CapCut tutorial's literal method of exporting a composite and placing it in the next photo, which stacks every earlier photo inside the corner.
- `iw_ x ih_` must have exactly the frame's aspect ratio. Otherwise, at full zoom, a one-pixel strip of the outer photo shows at an edge. The script rounds the inset to a whole multiple of the frame's reduced ratio: with `g = gcd(Ww, Hw)`, `iw = k * Ww/g` and `ih = k * Hw/g`.
- `format=rgb` keeps the overlay in RGB. The default (`yuv420`) would halve the color resolution.
- Corners use a sideways gap `mx = gx * Ww` and an up/down gap `my = gy * Hw`: TL `(mx, my)`, TR `(Ww-mx-iw, my)`, BL `(mx, Hw-my-ih)`, BR `(Ww-mx-iw, Hw-my-ih)`. `gx` and `gy` are drawn separately for each picture from the `--margin` range (default 0.05–0.10), so each zoom-out lands slightly differently, like the reference reel.
- Corner order: zoom-out 1 is always TR; after that, odd zoom-outs take a left corner and even ones a right corner, top or bottom picked at random. Alternating sides means the same corner can never come twice in a row. There is also no back-and-forth: four corners in a row may not go A, B, A, B, so once the order returns to a corner (A, B, A), the next pick avoids B. With the loop this is checked around the wrap too; the picker retries in the rare case the wrap leaves no legal choice, and `ping_pong` reports the first bounce in a `--positions` list. With the loop, the last zoom-out plays right before the first (TR) on replay, so if it falls on the right side it is forced to BR. `--positions` lists are checked against the same rules. Corners, gaps and zoom paths all come from `--seed`, on separate random streams, so setting `--positions` by hand leaves the gaps and paths unchanged.
- Base photos are built above output size, much like exporting the CapCut composition at high resolution. Early zoomed-in clips show only a small part of the outer photo, so the extra resolution keeps it crisp. That only works up to the source photo's own resolution, so `ss` follows it.

## Steps 2 and 3: the timeline and the zoom

Each photo after the first gets `copies` clips. Clip `i` (counting from 0) uses zoom

```
u_i = (d_0 + ... + d_i) / (d_0 + ... + d_last)     d_k random in [1 - chunk, 1 + chunk]
t   = ease(u_i)
z   = zmax ^ (1 - t)        where zmax = 1 / s
```

The random step sizes `d_k` (`--chunk`, default 0.35) make the steps uneven, like the reference reel, where one step shrinks the picture by 5% and the next by 37%. With `--chunk 0` they are all equal. `z = zmax` is the view where the inset exactly fills the frame. It is the starting point of the scale, but it is never rendered. That view is the previous photo alone, without its own inset, so showing it would make the overlay vanish for a beat at every transition. So clip 0 already sits one step out, where the new photo shows around the edges, and the last clip is `z = 1`. Apart from the opening frame, every frame has an overlay on screen. The zoom is spaced on a log scale, because equal ratios look like equal steps to the eye.

**The curve (default).** The reference reel never zooms straight into a corner. Its picture shrinks near the middle first and only then glides to its corner, so the path curves. The script reproduces that by choosing where the inset's centre sits on screen at each step, then working out the view from it:

```
c_x = start_x + (icx - start_x) * t ^ lag_x       start_x = 0.5 -/+ rand(0.06, 0.14)  (away from the corner)
c_y = start_y + (icy - start_y) * t ^ lag_y       start_y = 0.5 + rand(-0.04, 0.04)
origin = (icx - c_x / z,  icy - c_y / z)  clamped to [0, 1 - 1/z] on each axis
```

`(icx, icy)` is the inset's centre as a fraction of the photo, which is also where it ends up on screen at `z = 1`. `start_x` sits on the side of centre away from the corner (right of centre for a left corner, left of centre for a right corner), so the picture always travels across toward its corner. `lag_x` (1.2–1.9) holds the sideways glide back until the picture has shrunk, and `lag_y` (0.8–1.8) gives up/down its own timing, which bends the path. The clamp keeps the view inside the photo and can only push the picture further toward its corner, so it never steps back. A test over 100,000 views of all four corners found no backward step, no view outside the photo, and every first step on the far side of centre.

**The straight path (`--path straight`).** Zooming in on the inset's centre would drag the photo sideways as it zooms, so the straight path zooms around the inset's fixed point instead:

```
p = (x / (1 - s), y / (1 - s))
```

This is the one point that stays put when the whole frame shrinks onto the inset. A view zoomed by `z` around `p` shows the base-photo rectangle `origin = p * (1 - 1/z)`, `size = (Ww/z, Hw/z)`. At `z = 1` that is the whole photo, and at `z = zmax` it is exactly the inset. The view stays inside the photo at every step in between, so no black edges appear.

Both paths end in the same ffmpeg step: scale the base photo up and crop in output pixels, which avoids ffmpeg rounding a crop to whole base-photo pixels:

```bash
# f = z / ss ; scaled size = (Ww*f, Hw*f) ; crop offset = origin (in base-photo pixels) * f
ffmpeg -i base_k.png -vf "scale=SW:SH:flags=lanczos,crop=W:H:OX:OY" frame.png
```

The last clip is `base_k` scaled to `W x H`, and `--hold` lengthens that clip.

**The loop seam.** The opening frame is `base_1_loop` scaled to `W x H`, and the loop-back segment stops after clip `copies − 2`, so its full reveal is never rendered at the end. When the player wraps from the last frame to the first, it moves one zoom step, exactly like every other cut in the video. Anything that adds a pause or a fade at the end (`--end-hold`, an audio fade) makes the restart noticeable, which is why `--end-hold` is ignored while looping. With `--no-loop`, the opening frame is plain `norm_1` and the video ends on `base_n`.

Each still is shown for `clip` seconds, using the concat demuxer with a `duration` per file. The last file is listed twice, because the concat demuxer ignores the last entry's duration otherwise. Then `fps=30,format=yuv420p` and libx264 encode the result.

## Step 4: sharpen the enlarged inset

When zoomed in, the inset baked into `base_k` is shown larger than it was stored, so it's soft. On every clip with `z > 1`, lay the inset's sharp source (`INNER`, the same file step 1 shrank) over exactly that spot:

```
overlay size     = (iw * f, ih * f)
overlay position = (x * f - OX, y * f - OY)
```

```bash
ffmpeg -i base_k.png -i INNER.png -filter_complex \
  "[0:v]scale=SW:SH,crop=W:H:OX:OY[bg];[1:v]scale=OW:OH[ov];[bg][ov]overlay=OVX:OVY:format=rgb" frame.png
```

Always overlay the same file that was shrunk into the corner in step 1. With `--nested` that is the previous base photo, so the pictures nested inside it don't vanish or jump when the overlay switches on. With a border, shrink the overlay by the border on each side so the border stays visible.

Verification: subtract a sharpened frame from an unsharpened one. The two differ only inside the inset rectangle. If they differ outside it, the overlay is misaligned.

## Variants and where to change them

| Variant | Change |
|---|---|
| Inset placed anywhere (not just corners) | Pick any `(x, y)` that keeps the inset inside the photo. Both the curve and the fixed-point formula still work. |
| A different corner rhythm | Change `pick_corners` (and `order_problem`, which checks `--positions` lists). |
| Inset rotated or tilted | Rotate in step 1, and in step 4 rotate the overlay too. The zoom can no longer end exactly on the inset, so end clip 0 on a hard cut instead. |
| Continuous zoom instead of steps | `--copies` = fps × seconds per photo, `--clip` = 1/fps. |
| Film grain or a light leak on the whole video | A second pass over the MP4, e.g. `-vf "noise=alls=10:allf=t,eq=saturation=0.9"` |
| Title text | Needs an ffmpeg built with `drawtext` (libfreetype). Otherwise make a PNG of the text and `overlay` it in a second pass. |
| Loop that starts somewhere else | Rotate the photo list: whichever photo is listed first opens the video, and the loop closes on it. |
| Beat-synced cuts | Render with `--keep-frames`, rewrite the `duration` lines in `<name>_work/timeline.txt` from the song's beat times, then rerun just the final encode: `ffmpeg -f concat -safe 0 -i timeline.txt -i song.mp3 -vf fps=30,format=yuv420p -map 0:v -map 1:a -c:v libx264 -crf 16 -c:a aac -shortest out.mp4` |
