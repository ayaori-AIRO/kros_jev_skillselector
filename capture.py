"""Render balanced door-sign cases on the local Isaac Sim installation."""
import argparse
import csv
import random
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--layouts", type=int, default=10)
parser.add_argument("--out", type=Path, default=Path("door_cases"))
args, kit_args = parser.parse_known_args()
if args.layouts < 1:
    parser.error("layouts must be positive")
args.out.mkdir(parents=True, exist_ok=True)
import sys
sys.argv = [sys.argv[0], *kit_args]
from isaacsim import SimulationApp

app = SimulationApp({"headless": True})
try:
    import numpy as np
    import omni.replicator.core as rep
    import omni.usd
    from PIL import Image
    from pxr import Gf, UsdGeom, UsdLux

    stage = omni.usd.get_context().get_stage()
    def panel(name, xyz, size, color, angle=0):
        prim = UsdGeom.Cube.Define(stage, "/World/" + name)
        prim.CreateSizeAttr(1)
        prim.AddTranslateOp().Set(Gf.Vec3d(*xyz))
        prim.AddRotateYOp().Set(angle)
        prim.AddScaleOp().Set(Gf.Vec3f(*size))
        prim.CreateDisplayColorAttr([Gf.Vec3f(*color)])
        return prim

    panel("Wall", (0, .22, 1.6), (8, .2, 3.2), (.58,.56,.50))
    panel("Floor", (0, 0, -.08), (12, 12, .16), (.23,.22,.20))
    panel("Frame", (0, .03, 1.22), (1.45,.14,2.44), (.13,.10,.08))
    panel("Door", (0,-.06,1.18), (1.32,.10,2.36), (.31,.20,.13))
    panel("Handle", (.49,-.16,1.03), (.22,.09,.04), (.62,.62,.62))
    panel("Sign", (0,-.15,1.65), (.52,.04,.52), (.92,.92,.92))
    ring = UsdGeom.Sphere.Define(stage, "/World/GreenDisk")
    ring.CreateRadiusAttr(1)
    ring.AddTranslateOp().Set((0,-.19,1.65))
    ring.AddScaleOp().Set((.17,.018,.17))
    ring.CreateDisplayColorAttr([(0,.68,.04)])
    cross = [panel("Cross"+str(i), (0,-.19,1.65), (.08,.03,.39),
                   (.84,.012,.014), a) for i,a in enumerate((45,-45))]
    light = UsdLux.DomeLight.Define(stage, "/World/Light")
    light.CreateIntensityAttr(800)
    cam = UsdGeom.Camera.Define(stage, "/World/Camera")
    pose = cam.AddTransformOp()
    cam.CreateFocalLengthAttr(22)
    product = rep.create.render_product(cam.GetPath().pathString, (640,480))
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach(product)
    rng = random.Random(4103)
    rows = []
    for layout in range(args.layouts):
        eye = Gf.Vec3d(rng.uniform(-.65,.65),rng.uniform(-4.1,-3.2),rng.uniform(1.2,1.8))
        pose.Set(Gf.Matrix4d().SetLookAt(eye, Gf.Vec3d(0,0,1.25), Gf.Vec3d(0,0,1)).GetInverse())
        light.GetIntensityAttr().Set(rng.uniform(600,1000))
        for action in ("open_door","detour","inspect"):
            for obj, visible in [(ring,action=="open_door"), *((x,action=="detour") for x in cross)]:
                obj.GetVisibilityAttr().Set("inherited" if visible else "invisible")
            rep.orchestrator.step(rt_subframes=8)
            frame = np.asarray(rgb.get_data())
            if frame.shape[:2] != (480,640) or frame[:,:,:3].max() == frame[:,:,:3].min():
                raise RuntimeError("Invalid RGB capture")
            name = f"{rng.getrandbits(64):016x}.png"
            Image.fromarray(frame[:,:,:3]).save(args.out/name)
            rows.append((name,layout,action))
    with (args.out/"labels.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(("image","layout","expected"))
        w.writerows(rows)
finally:
    app.close()
