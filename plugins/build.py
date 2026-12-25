"""Copies the shared files from src into each plugin folder and builds the zips in dist. Run: python plugins/build.py"""
import os
import re
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "src", "chromadrop_core.py")
QT = os.path.join(HERE, "src", "chromadrop_qt.py")
VERSION = re.search(r'^VERSION = "([\d.]+)"', open(CORE, encoding="utf-8").read(), re.M).group(1)


def files(sub):
    base = os.path.join(HERE, sub)
    for root, dirs, names in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in sorted(names):
            p = os.path.join(root, n)
            yield p, os.path.relpath(p, base).replace(os.sep, "/")


def version_of(folder):
    """Blender has its own version in the manifest, the others follow the shared code."""
    manifest = os.path.join(HERE, folder, "blender_manifest.toml")
    if os.path.exists(manifest):
        return re.search(r'^version = "([\d.]+)"', open(manifest, encoding="utf-8").read(), re.M).group(1)
    return VERSION


def build(name, version, items):
    out = os.path.join(HERE, "dist", "%s_v%s.zip" % (name, version))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, dst in items:
            z.write(src, dst)
    print(out)


# host folder -> (zip name, where the shared files go, prefix inside the zip)
HOSTS = {
    "blender": ("MS_Chromadrop_Blender", "", "ms_chromadrop/", (CORE,)),
    "cinema4d": ("Chromadrop_C4D", "Chromadrop", "", (CORE,)),
    "houdini": ("Chromadrop_Houdini", "chromadrop/python", "", (CORE, QT)),
    "3dsmax": ("Chromadrop_3dsMax", "Chromadrop", "", (CORE, QT)),
}
for folder, (name, lib, prefix, shared) in HOSTS.items():
    if not os.path.isdir(os.path.join(HERE, folder)):
        continue
    # Every host folder gets its own copy, so it also runs without the zip. Edit only the ones in src.
    for src in shared:
        shutil.copyfile(src, os.path.join(HERE, folder, lib, os.path.basename(src)))
    build(name, version_of(folder), [(p, prefix + r) for p, r in files(folder)])
