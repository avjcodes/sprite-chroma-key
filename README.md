# sprite-chroma-key

Removes a green or magenta screen from sprite sheets where the background color drifts from frame to frame. Built for cleaning up AI-generated video frames, works on any strongly colored background.

## Why this exists

I generate 2D game animations with video models. You ask for a flat magenta background and the model gives you something else: noisy crimson with a pink glow bleeding onto the character, and a slightly different shade in every frame. A fixed-color key then fails twice. It leaves background pixels behind, and it eats the edge of the subject.

So this tool measures instead of assuming. Every frame gets its background color read from its own border pixels, and the key runs against that measured color.

## How it works

For each cell in the sheet:

1. Sample a ring of pixels around the border and take a circular mean of the saturated hues. That is the background hue for this frame.
2. Remove pixels near that hue at high saturation. A second, tighter hue window catches noisier background pixels at lower saturation.
3. Despill. Surviving pixels near the background hue are usually rim glow on the subject, so they get pulled toward their own luminance. The glow goes neutral instead of pink or green.
4. Erode the alpha edge a couple of pixels to clean the outline.

Cells with no measurable colored background (empty cells, normal footage) pass through untouched, so you can run it on a whole sheet safely.

## Install

Needs Python 3.8+ with NumPy and Pillow:

```
pip install -r requirements.txt
```

## Usage

```
python key_sheet.py in_sheet.png out_sheet.png --frame-size 1264x720
```

`--frame-size` is the cell size of your sheet grid. Leave it off to key a single image.

Everything else has a sane default and a flag if you need it:

```
--border 30            ring thickness used to sample the background
--erode 2              alpha erosion at the edge, in pixels
--kill-hue-dist 14     hue window (degrees) removed at high saturation
--kill-sat 0.45        saturation threshold for that window
--kill-hue-tight 8     tighter window that keys at lower saturation
--kill-sat-tight 0.30  saturation floor for the tight window
--spill-hue-dist 25    hue window treated as rim glow
--spill-sat 0.12       saturation floor for despill
--spill-strength 0.85  how hard spill is pushed toward gray (0 to 1)
--min-ring-pixels 100  below this, the frame is considered uncolored
```

## Tests

```
python -m pytest
```

The tests build synthetic frames (clean green, drifted magenta, no background) and check that the right pixels survive. No fixture images needed.

## Limitations

- The subject should stay away from the frame border, since that is where the background gets sampled. Sprites centered in their cells are the normal case and work fine.
- One dominant background color per frame. It will not handle gradients or scene footage.
- Subjects that share a hue with the background (a green character on a green screen) will lose pixels. Use a magenta screen for green subjects.

## License

MIT
