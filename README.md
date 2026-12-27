<p align="center">
  <a href="https://kumodot.github.io/Chromadrop/"><img src="og-image.png" alt="Chromadrop" width="820"></a>
</p>

<p align="center">
  <b>Pull color palettes from any image and copy the values straight into your 3D app.</b><br>
  <b>One click turns any palette into Cinema 4D swatches.</b><br>
  Free, single HTML file, runs 100% in the browser. Nothing is uploaded.
</p>

<p align="center">
  <a href="https://kumodot.github.io/Chromadrop/"><b>▶ Open Chromadrop</b></a> ·
  <a href="https://ko-fi.com/msouza3d"><b>☕ Support Marcelo Souza</b></a>
</p>

---

![Chromadrop main view](docs/screenshot-app.jpg)

## 🎨 Palettes straight into Cinema 4D

Build a palette in Chromadrop and send it to Cinema 4D's **Color Chooser swatches** in seconds. No manual typing, no color drift.

<p align="center">
  <img src="docs/chromadrop-c4d.gif" alt="Chromadrop palette landing in Cinema 4D swatches" width="640">
</p>

1. Open **Share → Apps → C4D script**, set the palette name, pick **Document** (saved with the .c4d) or **Global** (every project).
2. Hit **Copy** (or **Download .py**).
3. In Cinema 4D: **Extensions → Script Manager**, paste, **Execute**.

The palette shows up as a new swatch group named after your palette, with the exact same colors. Values are written as sRGB 0-1, which is what the Color Chooser expects. Tested on Cinema 4D 2025.3.

<p align="center">
  <img src="docs/chromadrop-c4d-share.jpg" alt="Share window, C4D tab with the generated script" width="820">
</p>

## 🎬 Color scripts from video

The **Video** tab turns a clip (or a folder of frames) into a Pixar-style color script: one column per sampled frame, its palette stacked light to dark, key frames underneath and one palette for the whole sequence. There's a contact sheet view too, with every sampled frame and its colors.

<p align="center">
  <img src="docs/chromadrop-color-script.png" alt="Color script of a short clip: palette bands per frame, key frames and the sequence palette" width="820">
</p>

1. Open the **Video** tab and drop an MP4 / WebM, or several images (sorted by name).
2. Pick how many frames to sample and switch between **Contact sheet** and **Color script** (palette bands, barcode or average).
3. **Copy image** or **Download PNG**. Click any frame to open it at full resolution in the Image module, or send the sequence palette to the panel.

## 🧩 Plugins for Blender and 3ds Max

Small versions of Chromadrop inside each app: open an image, extract, edit, sample a gradient, and send the colors to that app's materials, colors and ramps. They share the `.cdrop` file with the web app. Cinema 4D and Houdini versions are coming soon. Downloads and install steps are in [plugins/README.md](plugins/README.md).

## Features (v0.13.3)

- **Cinema 4D swatches**: generates a script that adds your palette to C4D's Color Chooser, Document or Global.
- **Gradient tool** (`G`): drag a line over the image and get the gradient under it, with as few stops as needed (Detail slider). Copy it as CSS, add the stops to the palette, or export it as a Cinema 4D gradient.
- **`.cdrop` files**: **Save .cdrop** (`Ctrl+S`) saves the palette with its gradient as a file you open here or in the plugins. Drop one on the image area or import it into the Library.
- **Library**: your palette library in a drawer over the image (`L`). Drag **To Library** onto it, name it, then load, add, save as `.cdrop`, rename, delete and reorder. Sort by name, date or color. Only colors and names are stored (in your browser), never the image. Export / import as `.json`.
- **ACEScg values**: every color also shows its ACEScg (AP1 linear) value, for raw numbers in an ACES render pipeline (VEX, Python, typed node values). Toggle in Settings.
- **Smart pins**: auto extract (weighted k-means in CIELAB) drops numbered pins on each dominant color. Controls for max colors, min coverage % and "snap to flat" (exact colors for flat art). Sliders update live.
- **Edit pins freely**: drag any pin to resample, click empty space to add one, select and press `Del` to remove. Pins you add or move are kept when you re-extract. Adjustable sample radius and loupe.
- **Harmonies**: click ✦ on any color for Complementary, Analogous, Triad, Split and Shades suggestions (computed in OKLCH, kept inside sRGB), or "Whole palette" for accents that fill hue gaps plus tinted neutrals. Click a suggestion to add it.
- **Value check**: View > Value (`V`) shows the image in grayscale, with Tones to split it into 2-5 value groups (notan-style). The Values strip sorts the palette dark to light and warns when two colors read the same in grayscale.
- **Remove similar**: drops auto colors that are too close to each other or to your pins (adjustable ΔE).
- **Auto names**: every color gets a short, unique, single-word name (`sage`, `jaffa`, `trout`...) from the nearest match in OKLab. Edit a name to lock it; "Auto-name" refreshes all.
- **Click to copy**: HEX, RGB 0-255, sRGB 0-1, Linear 0-1, HSV. Wrap styles: plain, Python tuple, VEX `{}`, `c4d.Vector()`, GLSL `vec3()`.
- **Blocks view**: the image rebuilt with only your palette colors, with mosaic block size and a cleanup filter that eats small specks. Export as PNG.
- **Copy all**: HEX / RGB / sRGB / Linear lists, Python list, VEX `vector[]`, CSS vars, JSON.
- **Video module**: drop a video (MP4 / WebM, whatever your browser plays) or a set of frames. Samples N frames and builds a **contact sheet** (thumbnails + palette per frame) and a **color script** (one column per frame as palette bands, barcode or average, with key frames). A **sequence palette** combines all frames into N colors. Send any frame to the Image module at full resolution, add a frame's colors, and export both views as PNG. Everything runs in the browser, nothing is uploaded.
- **Modules**: workspaces as tabs in the header (Image and Video, Board coming). Turn them on/off in Settings.

## Share

![Chromadrop share window](docs/screenshot-share.jpg)

One window, four categories:

- **Image**: PNG card, strip or grid, optional Extras (the open Harmonies and Values sections), with or without the image (turns itself off for palettes loaded from the Library or a link), names, HEX / RGB / Linear / ACEScg labels, dark or light theme. Download or copy straight into a chat.
- **Image → Spec sheet**: the palette as a document, one row per color with HEX, RGB, sRGB, Linear, ACEScg and HSV as real, selectable text. Download it as a PDF (vector swatches, no extra software) or a standalone HTML page where a click copies any value. Handy for client handoffs or to keep open next to your 3D app.
- **Viewer link**: the share link opens a read-only page made for whoever gets the palette. Big swatches with every value (HEX, RGB, sRGB, Linear, ACEScg, HSV), click to copy in the format and wrap style you work with (Python, VEX, c4d.Vector, GLSL), and one-click downloads: PNG card, PDF, Cinema 4D, Blender, Procreate, ASE, GPL, .cdrop. "Open in editor" goes to the full app. Untick "Link opens the read-only viewer" to share the editor instead, or "Show my credits in the viewer" to hand it over without the author name and Ko-fi button.
- **Text**: Markdown table (GitHub, Notion, Obsidian), Slack message, plain text, and a **link** where the palette lives in the URL (no upload). Whoever opens it can drop their own image and see it rebuilt with your palette in Blocks view.
- **3D plugins (.cdrop)**: the file for the Blender and 3ds Max plugins (Cinema 4D and Houdini coming soon). Same as the **Save .cdrop** button at the top.
- **Apps**: Procreate `.swatches`, ASE (Adobe, Affinity), GPL (GIMP, Krita, Inkscape), JSON, CSS, plus scripts to paste in Cinema 4D (swatches, gradient) and Blender if you don't use the plugins.

## Security

- Everything runs in your browser. Images are never uploaded; a share link only carries colors and names.
- Names from links or imported files are cleaned to one short line of letters, numbers, spaces and - _ . , & # + (everything else is dropped).
- Generated Python (Cinema 4D and Blender scripts, Copy all as Python) is built from a fixed template: names only appear inside escaped strings, and the result is checked line by line against the template. Anything unexpected is blocked.
- Share the link, not the script: whoever gets the link generates the script themselves in Chromadrop. Only run scripts from palettes you trust.

## Run

- **Online**: <https://kumodot.github.io/Chromadrop/>
- **Local**: double-click `Run_Chromadrop.bat`, or open `index.html` in any modern browser. No install, no build.

Load images with Open, drag and drop, or `Ctrl+V`. Shortcuts: `E` extract, `G` gradient, `Ctrl+S` save .cdrop, `B` blocks view, `L` library, `C` copy the card as an image, `V` value view, `Del` remove selected pin, `Esc` deselect.

## Notes on color space

sRGB 0-1 is the image value divided by 255. Linear 0-1 has the sRGB curve removed, which is what renderers use internally. If a 3D app's color field shows display values (most UI pickers do), use sRGB. If you type into a raw vector or parameter in a linear workflow, use Linear.

## Credits

Color names come from the [xkcd color survey](https://xkcd.com/color/rgb/) (CC0) and the [color-name-list](https://github.com/meodai/color-names) "short" list, Copyright (c) 2017 David Aerne, MIT License. Both filtered to short, single-word names.

---

<p align="center">
  Marcelo Souza / Kumodot.art - 2026 // <a href="https://instagram.com/msouza3d">@Msouza3d</a> · <a href="https://github.com/kumodot">GitHub</a><br>
  <a href="https://ko-fi.com/msouza3d">☕ Support Marcelo Souza on Ko-fi</a>
</p>
