# Chromadrop plugins

Small versions of [Chromadrop](https://kumodot.github.io/Chromadrop/) that live inside your 3D app. Each one opens an image, extracts the palette, lets you edit it, samples gradients along a line, previews and saves the palette card (or drops it in the scene as a textured plane), and sends the colors to that app's own materials, colors and ramps.

They all read and write `.cdrop`, the same file the web app uses, so a palette made in one place opens in all of them.

| App | Download | Sends to |
|---|---|---|
| Blender 4.2+ (tested on 5.3) | [MS_Chromadrop_Blender_v0.2.3.zip](dist/MS_Chromadrop_Blender_v0.2.3.zip) | Principled materials, object color, paint palettes, Color Ramps |
| 3ds Max 2025+ (tested on 2026) | [Chromadrop_3dsMax_v0.1.4.zip](dist/Chromadrop_3dsMax_v0.1.4.zip) | Physical materials, wirecolor, gradient as an OSL map |

**Cinema 4D** and **Houdini** versions are coming soon.

## Install

**Blender**: drag the zip into the Blender window (or Preferences > Add-ons > Install from Disk). It's in the sidebar (`N`), tab **Chromadrop**, in the 3D View, Image Editor and Shader Editor. Use **Open image** or drop an image on the panel. **Open in a window** shows it with the pins: click adds a color, drag moves it, right-click removes it. The gradient line is drawn there too.

**3ds Max**: unzip anywhere permanent and drag `Chromadrop.ms` into a viewport. After the first run it's also in Customize User Interface, category **Chromadrop**, to put on a toolbar or shortcut. If you move the folder, drag it in again.

## Color

Colors are picked and shown as sRGB and converted when they go into the scene.

**Blender** and **3ds Max** convert to the working space of the open scene (OCIO / ACEScg included).

Ramps in these apps usually blend in linear, so a gradient gets a few extra stops to keep the look it had on the image.

## Build

`python plugins/build.py` copies the shared code into each plugin folder (so they also run without the zip) and makes the zips in `plugins/dist`. Edit the shared code only in `plugins/src`, the copies are overwritten: `chromadrop_core.py` (color, extraction, files, pure Python) and `chromadrop_qt.py` (the Qt panel used in 3ds Max).

---

Marcelo Souza / Kumodot.art // [@Msouza3d](https://instagram.com/msouza3d) · [☕ Support on Ko-fi](https://ko-fi.com/msouza3d)
