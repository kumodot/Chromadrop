"""
MS Chromadrop - palettes and gradients from images, inside Blender.
Sidebar (N) > Chromadrop, in the 3D View, Image Editor and Shader Editor.

By Marcelo Souza / Kumodot.art (@Msouza3d). Support: https://ko-fi.com/msouza3d

CHANGELOG
v0.2.3 (2026-12-25)
  - "Card to scene": a plane in the shape of the card, with the card as its material.
v0.2.2 (2026-12-25)
  - "Preview card" shows the palette card in its own window: light or dark, with or without
    the image, then save it or copy it.
v0.2.1 (2026-12-25)
  - Credits and Ko-fi link.
v0.2.0 (2026-12-25)
  - Drop an image or a .cdrop file on the Chromadrop panel.
  - "Open image" only lists images (with thumbnails), "Open .cdrop" only palettes.
  - The empty panel says what to do, and the image shows in the panel.
  - "Open in a window": the image in its own window with numbered pins. Click adds a color,
    drag moves it, right-click removes it. Same as in the web app and the 3ds Max plugin.
v0.1.0 (2026-12-25)
  - First version: extract from an image, open and save .cdrop, palette card,
    materials, object colors, paint palettes, Color Ramps, gradient line.
"""
bl_info = {
    "name": "MS Chromadrop",
    "author": "Marcelo Souza / Kumodot.art",
    "version": (0, 2, 3),
    "blender": (4, 2, 0),
    "location": "Sidebar (N) > Chromadrop",
    "description": "Palettes and gradients from images, as materials and ramps",
    "doc_url": "https://kumodot.github.io/Chromadrop/",
    "category": "Material",
}

import os
import tempfile

import blf
import bpy
import numpy as np
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Color as BColor

from . import chromadrop_core as core

VERSION = "%d.%d.%d" % bl_info["version"]
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".tga", ".exr", ".hdr"}


TAB = "Chromadrop"
STATE = {"loading": False, "pick": False, "draw": None, "cache": (None, None)}


# ---------------------------------------------------------------- scene data
class CHROMADROP_PG_color(bpy.types.PropertyGroup):
    def _renamed(self, _ctx):
        clean = core.clean_text(self.name)
        if clean != self.name:
            self.name = clean

    # COLOR_GAMMA = display sRGB, so the picker and the eyedropper give the HEX people expect
    color: FloatVectorProperty(name="Color", subtype="COLOR_GAMMA", size=3, min=0, max=1)
    name: StringProperty(name="Name", update=_renamed)
    auto: BoolProperty()
    weight: FloatProperty(default=-1)
    # position on the image, -1 = none
    u: FloatProperty(default=-1)
    v: FloatProperty(default=-1)

    @property
    def rgb(self):
        return tuple(int(round(c * 255)) for c in self.color)


class CHROMADROP_PG_stop(bpy.types.PropertyGroup):
    pos: FloatProperty()
    color: FloatVectorProperty(subtype="COLOR_GAMMA", size=3, min=0, max=1)


def image_picked(st, _ctx):
    if st.image and not STATE["loading"]:
        load_from(st, st.image, os.path.splitext(st.image.name)[0])


class CHROMADROP_PG_state(bpy.types.PropertyGroup):
    title: StringProperty(name="Name", default="Palette", maxlen=core.TITLE_MAX)
    image: PointerProperty(name="Image", type=bpy.types.Image, update=image_picked, description="Use an image that is already in this file")
    colors: CollectionProperty(type=CHROMADROP_PG_color)
    active: IntProperty()
    stops: CollectionProperty(type=CHROMADROP_PG_stop)
    count: IntProperty(name="Colors", default=8, min=2, max=16, description="Max number of colors")
    similar: FloatProperty(name="Similar", default=12, min=2, max=40, description="Colors closer than this are merged")
    detail: IntProperty(name="Detail", default=45, min=1, max=100, description="How closely the gradient stops follow the image")
    card_light: BoolProperty(name="Light", description="Light background", update=lambda s, c: card_option(s, c))
    card_image: BoolProperty(name="Image", default=True, description="Show the image above the colors", update=lambda s, c: card_option(s, c))
    fmt: EnumProperty(name="Copy as", items=[(k, l, "") for k, l in core.FORMATS if k != "vex"])


def state(context):
    return context.scene.chromadrop


def get_palette(st):
    pal = core.Palette(core.clean_text(st.title, core.TITLE_MAX) or "Palette")
    for c in st.colors:
        has = c.u >= 0
        pal.colors.append(core.Color(c.rgb, c.name, bool(c.name), c.auto, c.weight if c.weight >= 0 else None,
                                     c.u if has else None, c.v if has else None))
    pal.stops = [(s.pos, tuple(int(round(x * 255)) for x in s.color)) for s in st.stops]
    return pal


def set_colors(st, colors):
    st.colors.clear()
    for c in colors:
        it = st.colors.add()
        it.color, it.name, it.auto = core.srgb01(c.rgb), c.name, c.auto
        it.weight = c.weight if c.weight is not None else -1
        it.u, it.v = (c.u, c.v) if c.u is not None else (-1, -1)
    st.active = min(st.active, max(0, len(st.colors) - 1))


def set_stops(st, stops):
    st.stops.clear()
    for pos, rgb in stops:
        s = st.stops.add()
        s.pos, s.color = pos, core.srgb01(rgb)


def scene_linear(rgb):
    """0-255 sRGB -> the scene's working space, whatever the OCIO config is."""
    return tuple(BColor(core.srgb01(rgb)).from_srgb_to_scene_linear())


def core_image(image):
    """bpy image -> core image (8-bit display sRGB, top row first, at most IMAGE_MAX)."""
    w, h = image.size
    if not w or not h:
        return None
    px = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[::-1]
    step = max(1, -(-max(w, h) // core.IMAGE_MAX))
    if step > 1:
        px = px[step // 2::step, step // 2::step]
    rgb = np.clip(px[..., :3], 0, 1)
    if image.is_float:
        rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(rgb, 1 / 2.4) - 0.055)
    out = np.empty(px.shape, dtype=np.uint8)
    out[..., :3] = np.rint(rgb * 255)
    out[..., 3] = np.rint(np.clip(px[..., 3], 0, 1) * 255)
    return out.shape[1], out.shape[0], out.tobytes()


# ---------------------------------------------------------------- card
def text_mask(w, h, ops):
    """Coverage (0-1) of every text op, drawn by blf into an image buffer. None if this Blender can't."""
    if not hasattr(blf, "bind_imbuf"):
        return None
    import imbuf
    buf = imbuf.new((w, h))
    for _, x, y, size, text, _rgb, bold, right in ops:
        blf.size(0, size)
        blf.color(0, 1, 1, 1, 1)
        if bold and hasattr(blf, "BOLD"):
            blf.enable(0, blf.BOLD)
        if right:
            x -= blf.dimensions(0, text)[0]
        with blf.bind_imbuf(0, buf):
            blf.position(0, x, h - y - size, 0)
            blf.draw_buffer(0, text)
        if bold and hasattr(blf, "BOLD"):
            blf.disable(0, blf.BOLD)
    path = os.path.join(tempfile.mkdtemp(prefix="chromadrop_"), "text.png")
    imbuf.write(buf, filepath=path)
    img = bpy.data.images.load(path)
    try:
        img.colorspace_settings.name = "Non-Color"
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(img)
        os.remove(path)
        os.rmdir(os.path.dirname(path))
    px = px.reshape(h, w, 4)[::-1]
    return px[..., 0] * px[..., 3]


def write_card(path, pal, img, dark=True):
    w, h, ops = core.card(pal, img[:2] if img else None, dark)
    cv = np.zeros((h, w, 3), dtype=np.float32)
    texts = [op for op in ops if op[0] == "text"]
    for op in ops:
        if op[0] == "text":
            continue
        x, y, rw, rh = op[1:5]
        if op[0] == "rect":
            cv[y:y + rh, x:x + rw] = op[5]
        elif op[0] == "image":
            src = np.frombuffer(img[2], dtype=np.uint8).reshape(img[1], img[0], 4)
            yi, xi = np.arange(rh) * img[1] // rh, np.arange(rw) * img[0] // rw
            part = src[yi][:, xi].astype(np.float32)
            a = part[..., 3:] / 255
            cv[y:y + rh, x:x + rw] = part[..., :3] * a + cv[y:y + rh, x:x + rw] * (1 - a)
        else:
            t = np.linspace(0, 1, rw)
            pos = [s[0] for s in op[5]]
            cv[y:y + rh, x:x + rw] = np.stack([np.interp(t, pos, [s[1][k] for s in op[5]]) for k in range(3)], -1)
    mask = text_mask(w, h, texts)
    if mask is not None:
        for _, x, y, size, _t, rgb, _b, right in texts:
            x0, x1 = (max(0, x - 700), x + 4) if right else (x, min(w, x + 900))
            m = mask[y - 4:y + int(size * 1.4), x0:x1, None]
            area = cv[y - 4:y + int(size * 1.4), x0:x1]
            # neighbors on the same line share the color, so blending twice is avoided by clearing the mask
            area[:] = area * (1 - m) + np.array(rgb, dtype=np.float32) * m
            mask[y - 4:y + int(size * 1.4), x0:x1] = 0
    out = bpy.data.images.new("chromadrop_card", w, h, alpha=False)
    try:
        px = np.ones((h, w, 4), dtype=np.float32)
        px[..., :3] = cv[::-1] / 255
        out.pixels.foreach_set(px.ravel())
        out.filepath_raw, out.file_format = path, "PNG"
        out.save()
    finally:
        bpy.data.images.remove(out)
    return mask is not None


CARD = "Chromadrop card"


def card_source(st):
    """The image to put on the card, or None."""
    return cached_image(st.image) if st.card_image and st.image and any(c.u >= 0 for c in st.colors) else None


def refresh_card(st):
    """Draw the card to a temp file and (re)load it. A file, so Blender never asks to save it on exit."""
    path = os.path.join(bpy.app.tempdir, "chromadrop_card.png")
    write_card(path, get_palette(st), card_source(st), not st.card_light)
    image = next((i for i in bpy.data.images if i.get("chromadrop_card")), None)
    if image is None:
        image = bpy.data.images.load(path)
        image.name = CARD
        image["chromadrop_card"] = True
    else:
        image.filepath = path
        image.reload()
    return image


def card_option(st, _ctx):
    if st.colors and any(i.get("chromadrop_card") for i in bpy.data.images):
        refresh_card(st)


def is_card(context):
    return context.area.type == "IMAGE_EDITOR" and context.space_data.image is not None and bool(context.space_data.image.get("chromadrop_card"))


# ---------------------------------------------------------------- operators
class NeedsColors:
    @classmethod
    def poll(cls, context):
        return bool(state(context).colors)


def cached_image(image):
    """core_image() of the last image, so dragging a pin doesn't read all the pixels every time."""
    key = (image.name, tuple(image.size), image.filepath)
    if STATE["cache"][0] != key:
        STATE["cache"] = (key, core_image(image))
    return STATE["cache"][1]


def do_extract(st):
    img = cached_image(st.image)
    if not img:
        return False
    mine = [c for c in get_palette(st).colors if not c.auto]
    pal = core.Palette(colors=core.extract(img, st.count, st.similar, keep=[c.rgb for c in mine]) + mine)
    pal.auto_names()
    set_colors(st, pal.colors)
    return True


def load_from(st, image, name):
    """Start over with this image."""
    STATE["loading"], STATE["cache"] = True, (None, None)
    try:
        st.image = image
    finally:
        STATE["loading"] = False
    st.title = core.clean_text(name, core.TITLE_MAX) or "Palette"
    st.colors.clear()
    st.stops.clear()
    return do_extract(st)


class OpenBase:
    index: IntProperty(name="Palette number", description="Which palette to take from a library file", default=1, min=1, options={"SKIP_SAVE"})

    def execute(self, context):
        st = state(context)
        name, ext = os.path.splitext(os.path.basename(self.filepath))
        if ext.lower() in (".cdrop", ".json"):
            try:
                pals = core.load(self.filepath)
            except (core.CdropError, OSError) as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            pal = pals[min(self.index, len(pals)) - 1]
            st.title, st.image = pal.name, None
            set_colors(st, pal.colors)
            set_stops(st, pal.stops)
            more = "" if len(pals) == 1 else " (%d palettes in the file)" % len(pals)
            self.report({"INFO"}, "Loaded %s, %d colors%s" % (pal.name, len(pal.colors), more))
            return {"FINISHED"}
        try:
            image = bpy.data.images.load(self.filepath, check_existing=True)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if not load_from(st, image, name):
            self.report({"ERROR"}, "Could not read that image")
            return {"CANCELLED"}
        for win in context.window_manager.windows:
            for area in win.screen.areas:
                old = area.spaces.active.image if area.type == "IMAGE_EDITOR" else None
                if area.type == "IMAGE_EDITOR" and not (old and old.get("chromadrop_card")):
                    area.spaces.active.image = image
        self.report({"INFO"}, "%d colors from %s" % (len(st.colors), image.name))
        return {"FINISHED"}


class CHROMADROP_OT_open(OpenBase, bpy.types.Operator, ImportHelper):
    """Pick an image file (PNG, JPG, WebP, TIFF, EXR...) and extract its colors"""
    bl_idname, bl_label, bl_options = "chromadrop.open", "Open image", {"REGISTER", "UNDO"}
    filter_glob: StringProperty(default=";".join("*" + e for e in sorted(IMAGE_EXT)), options={"HIDDEN"})
    filter_image: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})
    filter_folder: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})
    display_type: EnumProperty(items=[(k, k, "") for k in ("DEFAULT", "LIST_VERTICAL", "LIST_HORIZONTAL", "THUMBNAIL")],
                               default="THUMBNAIL", options={"HIDDEN", "SKIP_SAVE"})


class CHROMADROP_OT_open_cdrop(OpenBase, bpy.types.Operator, ImportHelper):
    """Pick a .cdrop palette saved in Chromadrop (web app or any of its plugins)"""
    bl_idname, bl_label, bl_options = "chromadrop.open_cdrop", "Open .cdrop", {"REGISTER", "UNDO"}
    filter_glob: StringProperty(default="*.cdrop;*.json", options={"HIDDEN"})


class CHROMADROP_OT_drop(OpenBase, bpy.types.Operator):
    """Extract the colors of the dropped image, or load the dropped .cdrop"""
    bl_idname, bl_label, bl_options = "chromadrop.drop", "Chromadrop: get the colors", {"INTERNAL", "UNDO"}
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})


def tab_open(area):
    """The sidebar of this area is open on the Chromadrop tab."""
    if area is None or area.type not in {"VIEW_3D", "IMAGE_EDITOR", "NODE_EDITOR"} or not area.spaces.active.show_region_ui:
        return False
    return any(r.type == "UI" and r.active_panel_category == TAB for r in area.regions)


class CHROMADROP_FH_image(bpy.types.FileHandler):
    bl_idname, bl_label, bl_import_operator = "CHROMADROP_FH_image", "Get the colors (Chromadrop)", "chromadrop.drop"
    bl_file_extensions = ";".join(sorted(IMAGE_EXT))

    @classmethod
    def poll_drop(cls, context):
        # only on the panel, so dropping on the viewport or on the nodes works as always
        on_panel = context.region is not None and context.region.type == "UI"
        return tab_open(context.area) and (on_panel or context.area.type == "IMAGE_EDITOR")


class CHROMADROP_FH_cdrop(bpy.types.FileHandler):
    bl_idname, bl_label, bl_import_operator = "CHROMADROP_FH_cdrop", "Chromadrop palette", "chromadrop.drop"
    bl_file_extensions = ".cdrop"

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type in {"VIEW_3D", "IMAGE_EDITOR", "NODE_EDITOR"}


class CHROMADROP_OT_extract(bpy.types.Operator):
    """Scan the image again. Colors you added stay"""
    bl_idname, bl_label, bl_options = "chromadrop.extract", "Extract", {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return state(context).image is not None

    def execute(self, context):
        if not do_extract(state(context)):
            self.report({"ERROR"}, "Could not read that image")
            return {"CANCELLED"}
        return {"FINISHED"}


class CHROMADROP_OT_edit(bpy.types.Operator):
    """Add, remove or move colors"""
    bl_idname, bl_label, bl_options = "chromadrop.edit", "Edit palette", {"UNDO", "INTERNAL"}
    action: EnumProperty(items=[(k, k, "") for k in ("ADD", "REMOVE", "UP", "DOWN", "CLEAR", "NAMES")])

    @classmethod
    def description(cls, _context, props):
        return {"ADD": "Add a color. Use its eyedropper to pick from anywhere", "REMOVE": "Remove the selected color",
                "UP": "Move up", "DOWN": "Move down", "CLEAR": "Remove every color and the gradient",
                "NAMES": "Name every color again"}[props.action]

    def execute(self, context):
        st = state(context)
        i, n = st.active, len(st.colors)
        if self.action == "ADD":
            c = st.colors.add()
            c.color, st.active = (.5, .5, .5), n
        elif self.action == "CLEAR":
            st.colors.clear()
            st.stops.clear()
        elif self.action == "NAMES":
            pal = get_palette(st)
            for c in pal.colors:
                c.named = False
            pal.auto_names()
            for it, c in zip(st.colors, pal.colors):
                it.name = c.name
        elif 0 <= i < n:
            if self.action == "REMOVE":
                st.colors.remove(i)
                st.active = min(i, n - 2)
            else:
                j = i + (-1 if self.action == "UP" else 1)
                if 0 <= j < n:
                    st.colors.move(i, j)
                    st.active = j
        return {"FINISHED"}


class CHROMADROP_OT_copy(NeedsColors, bpy.types.Operator):
    """Copy the value in the chosen format"""
    bl_idname, bl_label = "chromadrop.copy", "Copy"
    index: IntProperty(default=-1, options={"HIDDEN"})

    def execute(self, context):
        st = state(context)
        items = st.colors if self.index < 0 else [st.colors[self.index]]
        text = "\n".join(core.format_color(c.rgb, st.fmt) for c in items)
        context.window_manager.clipboard = text
        self.report({"INFO"}, "Copied " + (text if len(items) == 1 else "%d colors" % len(items)))
        return {"FINISHED"}


class CHROMADROP_OT_save(NeedsColors, bpy.types.Operator, ExportHelper):
    """Save the palette and the gradient as .cdrop, for Chromadrop and its other plugins"""
    bl_idname, bl_label, filename_ext = "chromadrop.save", "Save .cdrop", ".cdrop"
    filter_glob: StringProperty(default="*.cdrop", options={"HIDDEN"})

    def invoke(self, context, event):
        self.filepath = get_palette(state(context)).name.replace(" ", "_") + ".cdrop"
        return super().invoke(context, event)

    def execute(self, context):
        core.save(self.filepath, get_palette(state(context)), "Chromadrop for Blender v" + VERSION)
        self.report({"INFO"}, "Saved " + self.filepath)
        return {"FINISHED"}


class CHROMADROP_OT_card(NeedsColors, bpy.types.Operator, ExportHelper):
    """Save the palette card as PNG"""
    bl_idname, bl_label, filename_ext = "chromadrop.card", "Save card", ".png"
    filter_glob: StringProperty(default="*.png", options={"HIDDEN"})

    def invoke(self, context, event):
        self.filepath = get_palette(state(context)).name.replace(" ", "_") + "_card.png"
        return super().invoke(context, event)

    def execute(self, context):
        st = state(context)
        text = write_card(bpy.path.abspath(self.filepath), get_palette(st), card_source(st), not st.card_light)
        self.report({"INFO"}, "Saved " + self.filepath + ("" if text else " (this Blender version can't draw the labels)"))
        return {"FINISHED"}


def material_for(name, rgb):
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "use_nodes") and not mat.node_tree:
        mat.use_nodes = True
    lin = scene_linear(rgb) + (1.0,)
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            node.inputs["Base Color"].default_value = lin
    mat.diffuse_color = lin       # solid view matches
    return mat


def material_name(pal, c):
    return "%s %s" % (pal.name, c.name)


def paintable(context):
    return [o for o in context.selected_objects if o.type in {"MESH", "CURVE", "SURFACE", "FONT", "META", "CURVES", "GREASEPENCIL"}]


class CHROMADROP_OT_materials(NeedsColors, bpy.types.Operator):
    """One Principled material per color. Materials made before from this palette are updated"""
    bl_idname, bl_label, bl_options = "chromadrop.materials", "Make materials", {"REGISTER", "UNDO"}

    def execute(self, context):
        pal = get_palette(state(context))
        for c in pal.colors:
            get_material(pal, c).use_fake_user = True
        self.report({"INFO"}, "%d materials" % len(pal.colors))
        return {"FINISHED"}


def get_material(pal, c):
    """Reuse the material this palette made for this color name, with the current color."""
    name = material_name(pal, c)
    mat = bpy.data.materials.get(name)
    if mat is None or not mat.get("chromadrop"):
        mat = material_for(name, c.rgb)
        mat["chromadrop"] = True
        return mat
    lin = scene_linear(c.rgb) + (1.0,)
    mat.diffuse_color = lin
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED" and not node.inputs["Base Color"].is_linked:
            node.inputs["Base Color"].default_value = lin
    return mat


class CHROMADROP_OT_assign(NeedsColors, bpy.types.Operator):
    """Give the selected color to the selected objects"""
    bl_idname, bl_label, bl_options = "chromadrop.assign", "Assign", {"REGISTER", "UNDO"}
    mode: EnumProperty(items=[("MATERIAL", "Material", "Assign the color's material to the selected objects"),
                              ("OBJECT", "Object color", "Set the viewport object color of the selected objects"),
                              ("SPREAD", "One each", "Give each selected object the next color of the palette")])

    @classmethod
    def description(cls, _context, props):
        return {
            "MATERIAL": "Assign the selected color's material to the selected objects",
            "OBJECT": "Set the viewport object color of the selected objects",
            "SPREAD": "Give each selected object a material, going through the palette in order"}[props.mode]

    def execute(self, context):
        st = state(context)
        pal, obs = get_palette(st), paintable(context)
        if not obs:
            self.report({"WARNING"}, "Select some objects first")
            return {"CANCELLED"}
        for i, ob in enumerate(obs):
            c = pal.colors[i % len(pal.colors) if self.mode == "SPREAD" else min(st.active, len(pal.colors) - 1)]
            if self.mode == "OBJECT":
                ob.color = scene_linear(c.rgb) + (1.0,)
            elif ob.data.materials:
                ob.material_slots[ob.active_material_index].material = get_material(pal, c)
            else:
                ob.data.materials.append(get_material(pal, c))
        return {"FINISHED"}


class CHROMADROP_OT_paint_palette(NeedsColors, bpy.types.Operator):
    """Add as a palette for the paint modes (Color Palette panel)"""
    bl_idname, bl_label, bl_options = "chromadrop.paint_palette", "Paint palette", {"REGISTER", "UNDO"}

    def execute(self, context):
        pal = get_palette(state(context))
        out = bpy.data.palettes.new(pal.name)
        out.use_fake_user = True
        # newer versions keep palette colors in scene linear, older ones in display sRGB
        lin = bpy.types.PaletteColor.bl_rna.properties["color"].subtype == "COLOR"
        for c in pal.colors:
            out.colors.new().color = scene_linear(c.rgb) if lin else core.srgb01(c.rgb)
        self.report({"INFO"}, "Added palette " + out.name)
        return {"FINISHED"}


def fill_ramp(ramp, stops):
    stops = core.linear_stops(stops)
    ramp.color_mode, ramp.interpolation = "RGB", "LINEAR"
    while len(ramp.elements) > 1:
        ramp.elements.remove(ramp.elements[-1])
    for i, (pos, rgb) in enumerate(stops):
        e = ramp.elements[0] if i == 0 else ramp.elements.new(pos)
        e.position, e.color = pos, scene_linear(rgb) + (1.0,)
    return len(stops)


class CHROMADROP_OT_ramp(NeedsColors, bpy.types.Operator):
    """Send the gradient (or the whole palette, if there is no gradient) to the active Color Ramp node.
    With no Color Ramp selected, makes a new material with one"""
    bl_idname, bl_label, bl_options = "chromadrop.ramp", "Color Ramp", {"REGISTER", "UNDO"}

    def execute(self, context):
        pal = get_palette(state(context))
        node = getattr(context, "active_node", None)
        if node is not None and getattr(node, "color_ramp", None):
            n = fill_ramp(node.color_ramp, pal.gradient())
            self.report({"INFO"}, "%s: %d stops" % (node.name, n))
            return {"FINISHED"}
        mat = material_for(pal.name + " gradient", pal.colors[0].rgb)
        mat.use_fake_user = True
        tree = mat.node_tree
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        coord = tree.nodes.new("ShaderNodeTexCoord")
        sep = tree.nodes.new("ShaderNodeSeparateXYZ")
        ramp.location, sep.location, coord.location = (-300, 300), (-500, 300), (-700, 300)
        fill_ramp(ramp.color_ramp, pal.gradient())
        tree.links.new(coord.outputs["Generated"], sep.inputs[0])
        tree.links.new(sep.outputs["Z"], ramp.inputs[0])
        for n in tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                tree.links.new(ramp.outputs[0], n.inputs["Base Color"])
        for ob in paintable(context):
            if ob.data.materials:
                ob.material_slots[ob.active_material_index].material = mat
            else:
                ob.data.materials.append(mat)
        self.report({"INFO"}, "Made material " + mat.name)
        return {"FINISHED"}


class CHROMADROP_OT_line(bpy.types.Operator):
    """Drag a line over the image to sample a gradient"""
    bl_idname, bl_label, bl_options = "chromadrop.line", "Gradient line", {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.area and context.area.type == "IMAGE_EDITOR" and context.space_data.image

    def invoke(self, context, _event):
        STATE["pick"] = False
        self.img = core_image(context.space_data.image)
        if not self.img:
            self.report({"ERROR"}, "Could not read that image")
            return {"CANCELLED"}
        self.region = next(r for r in context.area.regions if r.type == "WINDOW")
        self.a = self.b = None
        self.stops = []
        self.handle = bpy.types.SpaceImageEditor.draw_handler_add(self.draw_line, (), "WINDOW", "POST_PIXEL")
        context.area.header_text_set("Drag a line over the image.  Esc: cancel")
        context.window.cursor_modal_set("CROSSHAIR")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def draw_line(self):
        if self.a is None or self.b is None:
            return
        import gpu
        from gpu_extras.batch import batch_for_shader
        sh = gpu.shader.from_builtin("UNIFORM_COLOR")
        for width, col in ((5, (0, 0, 0, .6)), (2, (1, 1, 1, 1))):
            gpu.state.line_width_set(width)
            sh.uniform_float("color", col)
            batch_for_shader(sh, "LINES", {"pos": [self.a, self.b]}).draw(sh)
        gpu.state.line_width_set(1)

    def uv(self, pt):
        u, v = self.region.view2d.region_to_view(*pt)
        return min(.9999, max(0, u)), min(.9999, max(0, 1 - v))

    def finish(self, context):
        bpy.types.SpaceImageEditor.draw_handler_remove(self.handle, "WINDOW")
        context.area.header_text_set(None)
        context.window.cursor_modal_restore()
        context.area.tag_redraw()

    def modal(self, context, event):
        pt = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
        if event.type in {"ESC", "RIGHTMOUSE"}:
            self.finish(context)
            return {"CANCELLED"}
        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            self.a = self.b = pt
        elif event.type == "MOUSEMOVE" and self.a:
            self.b = pt
            context.area.tag_redraw()
        elif event.type == "LEFTMOUSE" and event.value == "RELEASE" and self.a:
            self.finish(context)
            if abs(self.a[0] - pt[0]) + abs(self.a[1] - pt[1]) < 6:
                return {"CANCELLED"}
            st = state(context)
            stops = core.line_gradient(self.img, self.uv(self.a), self.uv(pt), st.detail)
            set_stops(st, stops)
            if not st.colors:
                pal = core.Palette(colors=[core.Color(rgb) for _p, rgb in stops])
                pal.auto_names()
                set_colors(st, pal.colors)
            self.report({"INFO"}, "Gradient: %d stops" % len(stops))
            return {"FINISHED"}
        elif event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            return {"PASS_THROUGH"}
        return {"RUNNING_MODAL"}


# ---------------------------------------------------------------- pins on the image
PIN = 11


def ui_scale():
    return bpy.context.preferences.system.ui_scale


def pin_px(region, c):
    return region.view2d.view_to_region(c.u, 1 - c.v, clip=False)


def draw_pins():
    """Numbered pins over the image, in any Image Editor with the Chromadrop tab open."""
    context = bpy.context
    st = getattr(context.scene, "chromadrop", None)
    if st is None or not st.image or context.space_data.image != st.image or not tab_open(context.area):
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    from math import cos, pi, sin
    sh, k = gpu.shader.from_builtin("UNIFORM_COLOR"), ui_scale()

    def disc(x, y, r, col):
        sh.uniform_float("color", col)
        ring = [(x + r * cos(a * pi / 16), y + r * sin(a * pi / 16)) for a in range(33)]
        batch_for_shader(sh, "TRI_FAN", {"pos": [(x, y)] + ring}).draw(sh)

    gpu.state.blend_set("ALPHA")
    for i, c in enumerate(st.colors):
        if c.u < 0:
            continue
        x, y = pin_px(context.region, c)
        sh.bind()
        disc(x, y, (PIN + 3) * k, (0, 0, 0, .5))
        disc(x, y, (PIN + 2) * k, (.88, .64, .23, 1) if i == st.active else (1, 1, 1, 1))
        # the region is drawn in display space, like the property
        disc(x, y, PIN * k, tuple(c.color) + (1,))
        text = str(i + 1)
        blf.size(0, 11 * k)
        blf.color(0, *(v / 255 for v in core.ink(c.rgb)), 1)
        w, h = blf.dimensions(0, text)
        blf.position(0, x - w / 2, y - h / 2, 0)
        blf.draw(0, text)
    gpu.state.blend_set("NONE")


class CHROMADROP_OT_pins(bpy.types.Operator):
    """Edit the colors on the image. Click: add. Drag: move. Right-click: remove. Esc or this button: stop"""
    bl_idname, bl_label, bl_options = "chromadrop.pins", "Pick on image", {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return state(context).image is not None and context.area and context.area.type == "IMAGE_EDITOR"

    def invoke(self, context, _event):
        if STATE["pick"]:
            STATE["pick"] = False
            return {"FINISHED"}
        context.space_data.image = state(context).image
        self.area, self.drag = context.area, -1
        self.region = next(r for r in context.area.regions if r.type == "WINDOW")
        STATE["pick"] = True
        context.workspace.status_text_set("Chromadrop   Click: add color   Drag: move   Right-click: remove   Esc: stop")
        context.window_manager.modal_handler_add(self)
        context.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def stop(self, context):
        STATE["pick"] = False
        context.workspace.status_text_set(None)
        try:
            self.area.tag_redraw()
        except ReferenceError:
            pass
        return {"FINISHED"}

    def over_image(self, event):
        """Mouse in the image region, not over the sidebar, header or toolbar that sit on top of it."""
        inside = False
        for r in self.area.regions:
            if r.width > 1 and r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height:
                if r.type != "WINDOW":
                    return False
                inside = True
        return inside

    def modal(self, context, event):
        try:
            alive = STATE["pick"] and self.area.type == "IMAGE_EDITOR"
        except ReferenceError:
            alive = False
        st = state(context)
        if not alive or st.image is None:
            return self.stop(context)
        if event.type == "ESC" and event.value == "PRESS":
            return self.stop(context)
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if self.drag >= 0:
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                self.drag = -1
                bpy.ops.ed.undo_push(message="Chromadrop color")
            elif event.type == "MOUSEMOVE" and self.drag < len(st.colors):
                self.put(st, st.colors[self.drag], x, y)
                self.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type not in {"LEFTMOUSE", "RIGHTMOUSE"} or event.value != "PRESS" or not self.over_image(event):
            return {"PASS_THROUGH"}
        near = (PIN + 4) * ui_scale()
        hit = -1
        for i, c in enumerate(st.colors):
            if c.u >= 0:
                px, py = pin_px(self.region, c)
                if (px - x) ** 2 + (py - y) ** 2 < near * near:
                    hit = i
        if event.type == "RIGHTMOUSE":
            if hit < 0:
                return {"PASS_THROUGH"}
            st.colors.remove(hit)
            st.active = max(0, min(st.active, len(st.colors) - 1))
            bpy.ops.ed.undo_push(message="Chromadrop remove color")
        else:
            if hit < 0:
                u, v = self.region.view2d.region_to_view(x, y)
                if not (0 <= u <= 1 and 0 <= v <= 1):
                    return {"PASS_THROUGH"}
                hit = len(st.colors)
                self.put(st, st.colors.add(), x, y)
            self.drag = st.active = hit
        self.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def put(self, st, c, x, y):
        img = cached_image(st.image)
        u, v = self.region.view2d.region_to_view(x, y)
        c.u, c.v = min(.9999, max(0, u)), min(.9999, max(0, 1 - v))
        c.color = core.srgb01(core.sample(img, c.u, c.v))
        c.auto, c.weight = False, -1
        pal = get_palette(st)      # name it (and only it) after its new color
        i = next(k for k, o in enumerate(st.colors) if o == c)
        pal.colors[i].named = False
        c.name = core.name_for(c.rgb, [o.name for k, o in enumerate(pal.colors) if k != i])


class CHROMADROP_OT_window(bpy.types.Operator):
    """Open the image in its own window, with the pins ready to edit"""
    bl_idname, bl_label, bl_options = "chromadrop.window", "Open in a window", {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return state(context).image is not None

    def execute(self, context):
        if not open_window(context, state(context).image, True):
            self.report({"ERROR"}, "Blender could not open a window")
            return {"CANCELLED"}
        return {"FINISHED"}


class CHROMADROP_OT_card_preview(NeedsColors, bpy.types.Operator):
    """See the palette card before saving it"""
    bl_idname, bl_label, bl_options = "chromadrop.card_preview", "Preview card", {"INTERNAL"}

    def execute(self, context):
        image = refresh_card(state(context))
        for win in context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == "IMAGE_EDITOR" and area.spaces.active.image == image:
                    return {"FINISHED"}      # already on screen, now up to date
        if not open_window(context, image, False):
            self.report({"ERROR"}, "Blender could not open a window")
            return {"CANCELLED"}
        return {"FINISHED"}


class CHROMADROP_OT_card_drop(NeedsColors, bpy.types.Operator):
    """Add a plane with the palette card as its texture, at the 3D cursor.
    The PNG is saved next to the .blend, or packed inside it if the file was never saved"""
    bl_idname, bl_label, bl_options = "chromadrop.card_drop", "Card to scene", {"REGISTER", "UNDO"}
    width: FloatProperty(name="Width", default=2, min=.001, subtype="DISTANCE")

    def execute(self, context):
        st = state(context)
        pal = get_palette(st)
        name = core.scene_name(pal)
        path = os.path.join(bpy.app.tempdir, "chromadrop_drop.png")
        write_card(path, pal, card_source(st), not st.card_light)
        if bpy.data.filepath:
            with open(path, "rb") as f:
                final = core.store(os.path.dirname(bpy.data.filepath), name, ".png", f.read())
            image = bpy.data.images.load(final, check_existing=True)
            image.filepath = bpy.path.relpath(final)
            where = "texture: " + final
        else:
            image = bpy.data.images.load(path)
            image.pack()
            where = "texture packed (file not saved yet)"
        image.name = name
        os.remove(path)
        w, h = self.width, self.width * image.size[1] / image.size[0]
        mesh = bpy.data.meshes.new(name)
        # standing up and facing the front view, the cursor is the middle of the bottom edge
        mesh.from_pydata([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, h), (-w / 2, 0, h)], [], [(0, 1, 2, 3)])
        uv = mesh.uv_layers.new(name="UVMap")
        for loop, co in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop.uv = co
        mat = material_for(name, (255, 255, 255))
        tree = mat.node_tree
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image, tex.location = image, (-300, 300)
        for n in tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                tree.links.new(tex.outputs["Color"], n.inputs["Base Color"])
                n.inputs["Roughness"].default_value = 1
                n.inputs["Specular IOR Level"].default_value = 0      # matte, so no highlight covers the colors
        tree.nodes.active = tex       # shown in Solid view with Color: Texture
        mesh.materials.append(mat)
        ob = bpy.data.objects.new(name, mesh)
        ob.location = context.scene.cursor.location
        context.scene.collection.objects.link(ob)
        layer = context.view_layer
        layer.update()       # the new object is only in layer.objects after this
        if ob.name in layer.objects and (layer.objects.active is None or layer.objects.active.mode == "OBJECT"):
            for o in list(layer.objects.selected):
                o.select_set(False)
            ob.select_set(True)
            layer.objects.active = ob
        self.report({"INFO"}, "Added %s, %s" % (ob.name, where))
        return {"FINISHED"}


class CHROMADROP_OT_card_copy(bpy.types.Operator):
    """Copy the card as an image"""
    bl_idname, bl_label, bl_options = "chromadrop.card_copy", "Copy card", {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return context.area is not None and is_card(context)

    def execute(self, context):
        region = next(r for r in context.area.regions if r.type == "WINDOW")
        with context.temp_override(region=region):
            bpy.ops.image.clipboard_copy()
        self.report({"INFO"}, "Card copied")
        return {"FINISHED"}


def open_window(context, image, pick):
    """New window with only an Image Editor and the Chromadrop tab."""
    before = set(w.as_pointer() for w in context.window_manager.windows)
    bpy.ops.wm.window_new()
    win = next((w for w in context.window_manager.windows if w.as_pointer() not in before), None)
    if win is None:
        return False
    area = win.screen.areas[0]
    area.type = "IMAGE_EDITOR"
    area.spaces.active.image = image
    area.spaces.active.show_region_ui = True
    if pick:
        STATE["pick"] = False
    bpy.app.timers.register(lambda: setup_window(win, 0, pick), first_interval=.15)
    return True


def setup_window(win, tries, pick):
    """The sidebar tab can only be picked after the window was drawn once."""
    try:
        area = win.screen.areas[0]
        side = next(r for r in area.regions if r.type == "UI")
        side.active_panel_category = TAB
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.image.view_all()
            # fit the image in the space left of the sidebar, which sits on top of the region
            w, h = area.spaces.active.image.size
            free = region.width - side.width
            zoom = min(free * .94 / w, region.height * .88 / h)
            bpy.ops.image.view_zoom_ratio(ratio=zoom)
            bpy.ops.image.view_pan(offset=(side.width / 2 / zoom, 0))
            if pick:
                bpy.ops.chromadrop.pins("INVOKE_DEFAULT")
    except (TypeError, StopIteration, RuntimeError, ReferenceError, IndexError):
        if tries < 10:
            bpy.app.timers.register(lambda: setup_window(win, tries + 1, pick), first_interval=.15)


# ---------------------------------------------------------------- UI
class CHROMADROP_UL_colors(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, _icon, _active, _prop, index=0):
        row = layout.row(align=True)
        sub = row.row()
        sub.ui_units_x = 2.4
        sub.prop(item, "color", text="")
        row.prop(item, "name", text="", emboss=False)
        op = row.operator("chromadrop.copy", text=core.to_hex(item.rgb), emboss=False)
        op.index = index


class ChromadropPanel:
    bl_label, bl_region_type, bl_category = "Chromadrop", "UI", TAB

    def draw(self, context):
        st, col = state(context), self.layout.column()
        if is_card(context):
            col.label(text="Palette card")
            row = col.row(align=True)
            row.prop(st, "card_light", toggle=True)
            sub = row.row(align=True)
            sub.enabled = st.image is not None
            sub.prop(st, "card_image", toggle=True)
            col.separator()
            big = col.column()
            big.scale_y = 1.4
            big.operator("chromadrop.card", icon="FILE_TICK")
            col.operator("chromadrop.card_drop", icon="MESH_PLANE")
            col.operator("chromadrop.card_copy", icon="COPYDOWN")
            col.operator("chromadrop.card_preview", text="Refresh", icon="FILE_REFRESH")
            return
        if not st.image and not st.colors:
            big = col.column()
            big.scale_y = 1.8
            big.operator("chromadrop.open", icon="IMAGE_DATA")
            col.label(text="or drop an image on this panel")
            if context.area.type == "VIEW_3D":
                col.label(text='and pick "Get the colors"')
            col.separator()
            col.operator("chromadrop.open_cdrop", icon="FILE_FOLDER")
            col.label(text="Already in this file:")
            col.prop(st, "image", text="")
            return
        row = col.row(align=True)
        row.operator("chromadrop.open", icon="IMAGE_DATA")
        row.operator("chromadrop.open_cdrop", icon="FILE_FOLDER")
        col.operator("chromadrop.save", icon="FILE_TICK")
        col.prop(st, "title")
        if st.image:
            in_editor = context.area.type == "IMAGE_EDITOR"
            if not in_editor:
                preview = st.image.preview_ensure()
                if preview:
                    col.template_icon(icon_value=preview.icon_id, scale=8)
                row = col.row()
                row.scale_y = 1.3
                row.operator("chromadrop.window", icon="WINDOW")
            else:
                row = col.row()
                row.scale_y = 1.3
                row.operator("chromadrop.pins", text="Stop picking" if STATE["pick"] else "Pick on image", icon="EYEDROPPER", depress=STATE["pick"])
            row = col.row(align=True)
            row.prop(st, "count")
            row.prop(st, "similar")
            col.operator("chromadrop.extract", icon="FILE_REFRESH")
        row = col.row()
        row.template_list("CHROMADROP_UL_colors", "", st, "colors", st, "active", rows=6)
        side = row.column(align=True)
        for act, icon in (("ADD", "ADD"), ("REMOVE", "REMOVE"), ("UP", "TRIA_UP"), ("DOWN", "TRIA_DOWN"), ("NAMES", "SORTALPHA"), ("CLEAR", "TRASH")):
            side.operator("chromadrop.edit", text="", icon=icon).action = act
        row = col.row(align=True)
        row.prop(st, "fmt", text="")
        row.operator("chromadrop.copy", text="Copy all").index = -1
        row = col.row(align=True)
        row.operator("chromadrop.card_preview", icon="IMAGE_DATA")
        row.operator("chromadrop.card")
        col.operator("chromadrop.card_drop", icon="MESH_PLANE")

        box = self.layout.box().column(align=True)
        box.label(text="Use it in the scene")
        row = box.row(align=True)
        row.operator("chromadrop.assign", text="Assign color").mode = "MATERIAL"
        row.operator("chromadrop.assign", text="One each").mode = "SPREAD"
        row = box.row(align=True)
        row.operator("chromadrop.materials")
        row.operator("chromadrop.assign", text="Object color").mode = "OBJECT"
        box.operator("chromadrop.paint_palette")

        box = self.layout.box().column(align=True)
        n = len(st.stops)
        box.label(text="Gradient: %d stops" % n if n else "Gradient: from the palette")
        if n:
            row = box.row(align=True)
            for s in st.stops[:16]:
                row.prop(s, "color", text="")
        if context.area.type == "IMAGE_EDITOR":
            row = box.row(align=True)
            row.operator("chromadrop.line")
            row.prop(st, "detail")
        else:
            box.label(text="Draw one in the window", icon="INFO")
        box.operator("chromadrop.ramp")
        col = self.layout.column(align=True)
        col.operator("wm.url_open", text="Chromadrop, plugin v" + VERSION, icon="URL").url = core.SITE
        row = col.row(align=True)
        row.operator("wm.url_open", text=core.HANDLE).url = core.INSTAGRAM
        row.operator("wm.url_open", text="Ko-fi", icon="FUND").url = core.KOFI
        col.label(text=core.CREDIT)


class CHROMADROP_PT_view3d(ChromadropPanel, bpy.types.Panel):
    bl_space_type = "VIEW_3D"


class CHROMADROP_PT_image(ChromadropPanel, bpy.types.Panel):
    bl_space_type = "IMAGE_EDITOR"


class CHROMADROP_PT_node(ChromadropPanel, bpy.types.Panel):
    bl_space_type = "NODE_EDITOR"


CLASSES = (CHROMADROP_PG_color, CHROMADROP_PG_stop, CHROMADROP_PG_state, CHROMADROP_OT_open, CHROMADROP_OT_open_cdrop,
           CHROMADROP_OT_drop, CHROMADROP_FH_image, CHROMADROP_FH_cdrop, CHROMADROP_OT_pins, CHROMADROP_OT_window, CHROMADROP_OT_card_preview,
           CHROMADROP_OT_card_copy, CHROMADROP_OT_card_drop, CHROMADROP_OT_extract,
           CHROMADROP_OT_edit, CHROMADROP_OT_copy, CHROMADROP_OT_save, CHROMADROP_OT_card, CHROMADROP_OT_materials,
           CHROMADROP_OT_assign, CHROMADROP_OT_paint_palette, CHROMADROP_OT_ramp, CHROMADROP_OT_line,
           CHROMADROP_UL_colors, CHROMADROP_PT_view3d, CHROMADROP_PT_image, CHROMADROP_PT_node)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.chromadrop = PointerProperty(type=CHROMADROP_PG_state)
    STATE["draw"] = bpy.types.SpaceImageEditor.draw_handler_add(draw_pins, (), "WINDOW", "POST_PIXEL")


def unregister():
    bpy.types.SpaceImageEditor.draw_handler_remove(STATE["draw"], "WINDOW")
    STATE["pick"] = False
    del bpy.types.Scene.chromadrop
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
