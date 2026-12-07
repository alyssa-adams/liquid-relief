# liquid-relief

Phone wallpapers that look like stirred liquid set in relief. A generated picture is
swirled like paint in water, its brightness becomes height, and the result is drawn as
a lit 3D terrain. A browser playground lets you light, colour and animate the shapes,
then save phone-sized stills and short clips for Live Photo wallpapers.

<p>
<img src="media/still-1.jpg" width="19%" alt="blue relief">
<img src="media/still-2.jpg" width="19%" alt="relief, second shape">
<img src="media/still-3.jpg" width="19%" alt="relief, third shape">
<img src="media/still-4.jpg" width="19%" alt="relief, fourth shape">
<img src="media/swirl.gif" width="19%" alt="the swirl settling into the still">
</p>

**Try it in the browser:** https://alyssa-adams.github.io/liquid-relief/
The online version uses draft-quality shapes and can't make new shapes or save videos.
Run it on your computer for those.

Everything is sized for an iPhone 14 Pro (1179 × 2556).

## Run it on your computer

You need Python 3, and ffmpeg if you want to save videos.

```
git clone https://github.com/alyssa-adams/liquid-relief.git
cd liquid-relief
pip install -r requirements.txt
python3 serve.py
```

Open http://127.0.0.1:8765/ in Chrome or Safari. The server only listens on your own computer.

The repo ships five shapes at draft quality. For sharper shapes, build the full-quality maps:

```
python3 relief.py --full                  # all shapes, about 2-3 minutes each
python3 relief.py --full marble-s94319    # or just one
```

The full maps come out identical to the ones these wallpapers were made from. The build leaves a
cache of about 120 MB per shape in `renders/.cache`, which you can delete afterwards.

## The playground

- **Shapes:** pick one, or make a new one with **Generate new shape**. The knobs set the number
  of eddies, swirl strength, eddy size, turbulence, band spacing, mass, height and terraces.
  A draft appears in a minute or two; the full-quality version follows a few minutes later.
- **Looks:** start from a preset, then change the light, gloss, relief, colour ramps and contrast.
  **Save look** keeps your own presets.
- **Preview:** Lock Screen and Home Screen overlays show where the clock and icons will sit.
- **Save still PNG** saves a 1179 × 2556 image.
- **Animate:** the shape swirls into the still. You can set:
  - the motion style: gentle, come alive, from calm, relax or breathe;
  - how far back along the swirl the clip starts;
  - whether it swirls into the still or goes out and back;
  - the speed curve;
  - a look to morph from, a light sweep, and an optional shimmer.

  **Save video (MP4)** writes an H.264 clip to `playground/videos/`.

## How it works

`relief.py` builds each shape in three steps:

1. **Source:** fractal noise, a brighter central mass, and fine wavy bands.
2. **Swirl:** a few Gaussian vortices plus noise make a steady flow. Every pixel is traced back
   along it for 150 steps.
3. **Height:** brightness, sharpened and lightly terraced, becomes height.

It saves the result as two map images per shape, plus the swirl's flow field.

The page then draws the maps in WebGL2. It shades the height with diffuse light and a sharp wet
highlight, then draws each screen column front to back as vertical spans, the old "voxel space"
terrain trick. That is what gives the streaked cliff faces.

**The animation is the swirl itself.** The flow doesn't change over time, so the picture at any
earlier moment equals the still sampled a few steps further along the flow. The page moves the
maps that way on the GPU and relights them every frame. When the remaining time reaches zero,
the frame *is* the still. So a clip always ends exactly on the picture you saved, with no jump
when a Live Photo settles.

## Putting it on an iPhone

Tested on an iPhone 14 Pro with iOS 27.2.1.

1. Keep clips at about 3 seconds. Converter apps trim longer ones, which cuts off the ending.
2. AirDrop the MP4 to the phone and turn it into a Live Photo with an app such as VideoToLive or
   intoLive.
3. In Photos, make the last frame the key photo: Edit, then the Live Photo button, drag to the
   end, then **Make Key Photo**.
4. Set it as the wallpaper:
   - **One Live Photo** (Lock Screen, then +, then Photos): the swirl plays when the phone wakes.
     If it says "Motion not available", cancel and try again.
   - **Photo Shuffle** with several: they rotate, but show as stills. The spatial scene (3D depth)
     effect worked on these images, though.

## Files

| Path | What it is |
|---|---|
| `playground/index.html` | the page: relief renderer, swirl animation, video export (WebGL2) |
| `serve.py` | local server for the page; runs new shapes and makes videos with ffmpeg |
| `relief.py` | the generator: source, swirl, height, maps and flow files; also renders stills in Python |
| `playground/maps/` | per shape: colour and height maps (`-x1` draft, `-x2` full) and the swirl flow (`-flow.bin`) |
| `playground/manifest-draft.json` | the shapes and preset looks the page reads (`manifest.json` once full-quality maps exist) |

## License

MIT, see [LICENSE](LICENSE).
