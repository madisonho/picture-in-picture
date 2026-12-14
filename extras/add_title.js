// Draws a two-part title ("fall" on the left, "on film" on the right) onto a transparent PNG,
// in the style of the picture-in-picture recap trend: small white lowercase text at mid-height,
// each half a little in from its edge, with a faint soft shadow. macOS only (uses AppKit).
//
//   osascript -l JavaScript add_title.js OUT.png WIDTH HEIGHT LEFT RIGHT FONT SIZE MARGIN [CENTRE]
//   osascript -l JavaScript add_title.js "$PWD/title.png" 1080 1080 "fall" "on film" HelveticaNeue-CondensedBold 56 65
//
// OUT must be an absolute path. FONT is a PostScript name (HelveticaNeue, HelveticaNeue-CondensedBold, ...).
// CENTRE is how far down the text sits, 0-1 (default 0.5). Then lay it over the video:
//
//   ffmpeg -i recap.mp4 -i title.png -filter_complex "[0:v][1:v]overlay=0:0:format=rgb,format=yuv420p" \
//          -fps_mode passthrough -c:v libx264 -crf 16 -preset slow -movflags +faststart recap_titled.mp4
ObjC.import("AppKit");
function run(argv) {
  const [out, W, H, left, right, fontName, size, margin, centre] = argv;
  const w = +W, h = +H, fs = +size, m = +margin, cy = +(centre || 0.5);
  const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    null, w, h, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  rep.size = $.NSMakeSize(w, h);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  const font = $.NSFont.fontWithNameSize(fontName, fs);
  if (font.isNil()) throw "font not found: " + fontName;
  const attrs = $.NSMutableDictionary.alloc.init;
  attrs.setObjectForKey(font, $.NSFontAttributeName);
  attrs.setObjectForKey($.NSColor.whiteColor, $.NSForegroundColorAttributeName);
  // Faint soft shadow so white text still reads on light photos.
  const sh = $.NSShadow.alloc.init;
  sh.setShadowColor($.NSColor.colorWithCalibratedWhiteAlpha(0, 0.45));
  sh.setShadowBlurRadius(fs * 0.16);
  sh.setShadowOffset($.NSMakeSize(0, -fs * 0.02));
  attrs.setObjectForKey(sh, $.NSShadowAttributeName);
  // Centre the capital-height band on the line `cy` of the way down the frame
  // (AppKit's y axis points up; drawAtPoint puts the line's bottom, below the descender, at y).
  const y = h * (1 - cy) - font.capHeight / 2 + font.descender;
  const put = (text, alignRight) => {
    const s = $(text);
    const tw = s.sizeWithAttributes(attrs).width;
    s.drawAtPointWithAttributes($.NSMakePoint(alignRight ? w - m - tw : m, y), attrs);
  };
  put(left, false); put(right, true);
  $.NSGraphicsContext.restoreGraphicsState;
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(out, true);
  return "ok";
}
