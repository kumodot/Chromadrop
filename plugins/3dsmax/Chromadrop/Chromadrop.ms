/*
Chromadrop for 3ds Max. Drag this file into a viewport, or Scripting > Run Script.
Keep the .py files beside it (in the repo it also finds them in plugins/src). After the first run it is also in Customize UI, category "Chromadrop".
*/
global Chromadrop_File = getSourceFileName()
(
	local m = "macroScript Chromadrop category:\"Chromadrop\" buttontext:\"Chromadrop\" tooltip:\"Chromadrop\" (on execute do fileIn @\"" + Chromadrop_File + "\")"
	try (execute m) catch ()
	python.execute ("import os, sys, importlib\n" + \
		"from pymxs import runtime as rt\n" + \
		"d = os.path.dirname(str(rt.Chromadrop_File))\n" + \
		"src = os.path.normpath(os.path.join(d, '..', '..', 'src'))\n" + \
		"[sys.path.insert(0, p) for p in (src, d) if os.path.isdir(p) and p not in sys.path]\n" + \
		"import chromadrop_core, chromadrop_qt, chromadrop_max\n" + \
		"[importlib.reload(m) for m in (chromadrop_core, chromadrop_qt, chromadrop_max)]\n" + \
		"chromadrop_max.launch()\n")
)
