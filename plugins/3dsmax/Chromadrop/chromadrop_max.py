"""
Chromadrop for 3ds Max. Opened by Chromadrop.ms.

By Marcelo Souza / Kumodot.art (@Msouza3d). Support: https://ko-fi.com/msouza3d

CHANGELOG
v0.1.4 (2026-12-25)
  - "Drop in scene" in the card window: a plane in the shape of the card, with the card as its material.
v0.1.3 (2026-12-25)
  - The card window takes the shape of the card.
v0.1.2 (2026-12-25)
  - Palette card: preview with light or dark theme and with or without the image, then copy or save.
v0.1.1 (2026-12-25)
  - Credits and Ko-fi link.
v0.1.0 (2026-12-25)
  - First version: Physical materials, wirecolor, gradient as an OSL map.
"""
import pymxs
from pymxs import runtime as rt

import chromadrop_core as core
import chromadrop_qt as ui

QtCore, QtWidgets = ui.QtCore, ui.QtWidgets


def scene_values(rgb):
    """0-255 sRGB -> 0-1 values that Max shows as that color, for the current color management mode."""
    mgr = getattr(rt, "ColorPipelineMgr", None)
    if mgr is None:                                    # before 2024: gamma workflow
        return [(v / 255.0) ** 2.2 for v in rgb]
    mode = str(mgr.Mode).lower()
    if "unmanaged" in mode:
        return list(core.srgb01(rgb))
    if "gamma" in mode:
        return [(v / 255.0) ** float(mgr.DisplayGamma) for v in rgb]
    r, g, b = core.linear(rgb)
    out = mgr.ConvertColor(rt.Point4(r, g, b, 1.0), mgr.LinearSRGBColorSpace, targetColorSpace=mgr.RenderingColorSpace)
    return [out.x, out.y, out.z]


def max_color(rgb):
    return rt.Color(*[v * 255.0 for v in scene_values(rgb)])


def material(panel, c):
    """The Physical material of a color. Found by name in the scene, so using a color twice reuses it."""
    name = "%s %s" % (panel.pal.name, c.name)
    for m in rt.sceneMaterials:
        if str(m.name) == name and rt.classOf(m) == rt.PhysicalMaterial:
            m.base_color = max_color(c.rgb)
            return m
    m = rt.PhysicalMaterial()
    m.name = name
    m.base_color = max_color(c.rgb)
    return m


def selection():
    return [n for n in rt.selection if rt.superClassOf(n) in (rt.GeometryClass, rt.shape)]


def assign(panel):
    c, nodes = panel.current_color(), selection()
    if c is None or not nodes:
        return "Select a color here and some objects"
    with pymxs.undo(True, "Chromadrop material"):
        m = material(panel, c)
        for n in nodes:
            n.material = m
    rt.redrawViews()
    return "%s on %d objects" % (c.name, len(nodes))


def spread(panel):
    nodes, cols = selection(), panel.pal.colors
    if not nodes:
        return "Select some objects"
    with pymxs.undo(True, "Chromadrop materials"):
        mats = [material(panel, c) for c in cols[:len(nodes)]]
        for i, n in enumerate(nodes):
            n.material = mats[i % len(mats)]
    rt.redrawViews()
    return "%d materials on %d objects" % (len(mats), len(nodes))


def wirecolor(panel):
    c, nodes = panel.current_color(), selection()
    if c is None or not nodes:
        return "Select a color here and some objects"
    with pymxs.undo(True, "Chromadrop wirecolor"):
        for n in nodes:
            n.wirecolor = max_color(c.rgb)
    rt.redrawViews()
    return "%s on %d objects" % (c.name, len(nodes))


def to_editor(items):
    """Show materials or maps in the Slate view if it is open, otherwise in the Compact editor slots."""
    if rt.sme.isOpen():
        view = rt.sme.GetView(rt.sme.activeView)
        if view is not None:
            for i, m in enumerate(items):
                view.CreateNode(m, rt.Point2(0, i * 160))
            return "in the Slate view"
    first = int(rt.medit.GetActiveMtlSlot())
    items = items[:25 - first]
    for i, m in enumerate(items):
        rt.meditMaterials[first - 1 + i] = m          # pymxs arrays count from 0
    return "in editor slots %d to %d" % (first, first + len(items) - 1)


def materials(panel):
    mats = [material(panel, c) for c in panel.pal.colors]
    return "%d materials %s" % (len(mats), to_editor(mats))


def gradient_osl(panel):
    """OSL source of the gradient. Only numbers go into the code."""
    stops = core.linear_stops(panel.pal.gradient())       # OSL blends in linear
    n = len(stops)
    pos = ", ".join("%.5f" % s[0] for s in stops)
    cols = ", ".join("color(%.6f, %.6f, %.6f)" % tuple(scene_values(s[1])) for s in stops)
    return """// Gradient made with Chromadrop
shader ChromadropGradient(
    vector UVW = vector(u, v, 0),
    int Axis = 0 [[ string widget = "mapper", string options = "U:0|V:1|W:2" ]],
    output color Out = 0)
{
    float Pos[%d] = { %s };
    color Col[%d] = { %s };
    float t = mod(UVW[Axis], 1.0);
    Out = Col[0];
    for (int i = 1; i < %d; i++)
        if (t > Pos[i - 1])
            Out = mix(Col[i - 1], Col[i], clamp((t - Pos[i - 1]) / max(Pos[i] - Pos[i - 1], 1e-6), 0.0, 1.0));
}
""" % (n, pos, n, cols, n)


def gradient(panel):
    osl = rt.OSLMap()
    osl.OSLCode = gradient_osl(panel)
    osl.name = panel.pal.name + " gradient"
    return "Gradient map " + to_editor([osl])


CARD_WIDTH = 100.0      # scene units


def drop_card(panel, qimage):
    """Plane standing on the grid, facing the front view. The PNG goes next to the .max, or in the images folder if it was never saved."""
    saved = str(rt.maxFilePath)
    folder = saved or str(rt.getDir(rt.Name("image")))
    name = core.scene_name(panel.pal)
    path = core.store(folder, name, ".png", ui.png_bytes(qimage))
    height = CARD_WIDTH * qimage.height() / qimage.width()
    with pymxs.undo(True, "Chromadrop card"):
        tex = rt.Bitmaptexture(filename=path)
        tex.name = name
        mat = rt.PhysicalMaterial()
        mat.name = name
        mat.base_color_map = tex
        mat.reflectivity = 0.0         # matte, so no highlight covers the colors
        mat.roughness = 1.0
        node = rt.Plane(width=CARD_WIDTH, length=height, widthsegs=1, lengthsegs=1)
        node.name = name if rt.getNodeByName(name) is None else rt.uniqueName(name + "_")
        rt.rotate(node, rt.eulerAngles(90, 0, 0))
        node.pos = rt.Point3(0, 0, height / 2.0)
        node.material = mat
        rt.showTextureMap(mat, tex, True)
        rt.select(node)
    rt.redrawViews()
    return ("Added %s, texture: %s" if saved else "Added %s. Scene not saved yet, texture: %s") % (node.name, path)


class Host(object):
    drop_card = staticmethod(drop_card)
    name = "3ds Max"
    formats = "rgb"
    spaces = []
    actions = [
        ("Assign material", "A Physical material with the selected color, on the selected objects", assign),
        ("One each", "A Physical material for each selected object, going through the palette in order", spread),
        ("Wirecolor", "The selected color as wirecolor of the selected objects", wirecolor),
        ("Materials to editor", "All colors as Physical materials: Slate view if open, otherwise editor slots from the active one", materials),
        ("Gradient to editor", "The gradient as an OSL map, in the material editor", gradient),
    ]
    convert = staticmethod(scene_values)

    def start_dir(self):
        return str(rt.maxFilePath) or str(rt.getDir(rt.Name("image")))


def launch():
    parent = None
    try:
        import qtmax
        parent = qtmax.GetQMaxMainWindow()
    except Exception:
        pass
    app = QtWidgets.QApplication.instance()
    for w in app.topLevelWidgets():
        if w.objectName() == "chromadrop_window":
            w.close()
            w.deleteLater()
    win = QtWidgets.QWidget(parent, QtCore.Qt.Window)
    win.setObjectName("chromadrop_window")
    panel = ui.ChromadropPanel(Host())
    win.setWindowTitle(panel.windowTitle())
    lay = QtWidgets.QVBoxLayout(win)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(panel)
    win.resize(440, 860)
    win.show()
    return panel
