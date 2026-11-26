"""Build editable standalone USD scenes and render their observation cameras."""
import argparse
from pathlib import Path

from isaacsim import SimulationApp

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--scene", choices=("shelf", "doorway", "corridor", "drawer"))
parser.add_argument("--capture-existing", type=Path, metavar="RGB_DIR",
                    help="Read the saved USD and write individual camera frames")
args, _ = parser.parse_known_args()

app = SimulationApp({"headless": True})

import numpy as np
import omni.replicator.core as rep
import omni.timeline
import omni.usd
from shelf_camera import save_wrist_rgbd
from PIL import Image
from pxr import Gf, Usd, UsdGeom, UsdLux, UsdPhysics

ROOT = Path(__file__).resolve().parent / "scenes"
WOOD = (.43, .24, .11)
METAL = (.14, .18, .20)
WHITE = (.82, .82, .75)
TEAL = (.03, .29, .32)


class Scene:
    def __init__(self, name, eye, target):
        self.path = ROOT / (name + ".usda")
        self.stage = Usd.Stage.CreateInMemory()
        stage = self.stage
        world = UsdGeom.Xform.Define(stage, "/World")
        stage.SetDefaultPrim(world.GetPrim())
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        stage.SetTimeCodesPerSecond(24)
        stage.SetFramesPerSecond(24)
        stage.SetStartTimeCode(0)
        stage.SetEndTimeCode(120)
        cam = UsdGeom.Camera.Define(stage, "/World/Camera")
        cam.CreateFocalLengthAttr(18)
        cam.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(
            Gf.Vec3d(*eye), Gf.Vec3d(*target), Gf.Vec3d(0,0,1)).GetInverse())
        stage.GetRootLayer().customLayerData = {"cameraSettings": {
            "Perspective": {"position": Gf.Vec3d(*eye), "target": Gf.Vec3d(*target)},
            "boundCamera": "/World/Camera"}}
        UsdLux.DomeLight.Define(stage, "/World/Sky").CreateIntensityAttr(700)
        light = UsdLux.DistantLight.Define(stage, "/World/Sun")
        light.CreateIntensityAttr(900)
        light.CreateAngleAttr(12)
        light.AddRotateXYZOp().Set((25,-35,15))

    def part(self, path, pos, size, color, shape="box", tilt=0):
        if shape == "box":
            obj = UsdGeom.Cube.Define(self.stage, "/World/" + path)
            obj.CreateSizeAttr(1)
        else:
            obj = UsdGeom.Cylinder.Define(self.stage, "/World/" + path)
            obj.CreateHeightAttr(1)
            obj.CreateRadiusAttr(.5)
        obj.AddTranslateOp().Set(pos)
        if tilt:
            obj.AddRotateYOp().Set(tilt)
        obj.AddScaleOp().Set(size)
        obj.CreateDisplayColorAttr([color])
        return obj

    def group(self, name):
        return UsdGeom.Xform.Define(self.stage, "/World/" + name)


def slide(group, start, end):
    op = group.AddTranslateOp()
    op.Set(start)
    for t, pos in [(0,start),(35,start),(60,end),(120,end)]:
        op.Set(pos,t)


def mount_wrist_camera(scene, base, target_center):
    # Use the asset's authored home pose to aim once, then inherit all hand motion.
    asset = Usd.Stage.Open(str(ROOT / "assets/panda.usdc"))
    hand = next(prim for prim in asset.Traverse() if prim.GetName() == "panda_hand")
    hand_path = "/World/Panda/" + str(hand.GetPath().MakeRelativePath(asset.GetDefaultPrim().GetPath()))
    hand_pose = UsdGeom.XformCache().GetLocalToWorldTransform(hand)
    inverse = hand_pose.GetInverse()
    eye = inverse.TransformDir(Gf.Vec3d(.025, .075, 0))
    target = inverse.Transform(target_center - base)
    up = inverse.TransformDir(Gf.Vec3d(0, 0, 1))
    mount_path = hand_path + "/WristSensor"
    sensor = UsdGeom.Xform.Define(scene.stage, mount_path)
    sensor.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye, target, up).GetInverse())
    housing = UsdGeom.Cube.Define(scene.stage, mount_path + "/Housing")
    housing.CreateSizeAttr(1)
    housing.AddTranslateOp().Set((0, 0, .015))
    housing.AddScaleOp().Set((.075, .03, .03))
    housing.CreateDisplayColorAttr([METAL])
    camera = UsdGeom.Camera.Define(scene.stage, mount_path + "/WristDepthCamera")
    camera.AddTranslateOp().Set((0, 0, -.002))
    camera.CreateFocalLengthAttr(14)
    camera.CreateHorizontalApertureAttr(20.96)
    camera.CreateVerticalApertureAttr(15.72)
    camera.CreateClippingRangeAttr((.03, 5.0))


def shelf():
    s = Scene("01_tabletop", (.28, -2.75, 1.49), (-.16, -.12, 1.08))
    p = s.part
    p("Floor", (0, 0, -.06), (9, 9, .12), (.36, .38, .39))
    p("Wall", (0, .62, 1.6), (9, .12, 3.2), WHITE)
    for i, height in enumerate((.18, .91, 1.58, 2.05)):
        p(f"Shelf/Board{i}", (0, 0, height), (1.72, .76, .05), WOOD)
    for i, x in enumerate((-.85, .85)):
        p(f"Shelf/Upright{i}", (x, 0, 1.04), (.045, .76, 2.08), METAL)
    p("Shelf/Back", (0, .38, 1.12), (1.72, .025, 1.88), (.52, .51, .45))
    p("Storage/LowerBin", (-.42, 0, .355), (.46, .44, .30), TEAL)
    p("Storage/UpperCarton", (.47, .07, 1.73), (.32, .34, .25), (.54, .36, .19))

    level = .935
    block_size = (.045, .055, .18)
    block_center = Gf.Vec3d(.105, .15, level + block_size[2]/2)
    block = p("TargetBlock", block_center, block_size, (.035, .32, .72))
    UsdPhysics.RigidBodyAPI.Apply(block.GetPrim())
    UsdPhysics.MassAPI.Apply(block.GetPrim()).CreateMassAttr(.08)
    crate = s.group("CardboardBox")
    p("CardboardBox/Body", (0, 0, .11), (.40, .24, .22), (.62, .39, .18))
    p("CardboardBox/Tape", (0, 0, .221), (.06, .24, .003), (.89, .71, .47))
    p("CardboardBox/GripTab", (-.15, -.09, .244), (.032, .042, .048), (.56, .35, .16))
    UsdPhysics.RigidBodyAPI.Apply(crate.GetPrim())
    UsdPhysics.MassAPI.Apply(crate.GetPrim()).CreateMassAttr(.22)
    crate.AddTranslateOp().Set((-.095, -.16, level))
    for prim in s.stage.Traverse():
        if prim.IsA(UsdGeom.Cube) or prim.IsA(UsdGeom.Cylinder):
            UsdPhysics.CollisionAPI.Apply(prim)

    mount = Gf.Vec3d(-.60, -.91, .77)
    stand = p("ArmStand", (mount[0], mount[1], mount[2]/2),
              (.28, .28, mount[2]), METAL)
    UsdPhysics.CollisionAPI.Apply(stand.GetPrim())
    arm = s.group("Panda")
    arm.AddTranslateOp().Set(mount)
    arm.GetPrim().GetReferences().AddReference("./assets/panda.usdc")
    mount_wrist_camera(s, mount, block_center)
    anchor = UsdPhysics.FixedJoint.Define(s.stage, "/World/Panda/Physics/root_joint")
    anchor.CreateBody0Rel().SetTargets([])
    anchor.CreateLocalPos0Attr().Set(Gf.Vec3f(mount))
    UsdPhysics.Scene.Define(s.stage, "/World/PhysicsScene")
    return s


def drawer():
    from drawer_scene import build
    return build(Scene, ROOT)


def doorway():
    s = Scene("02_doorway", (1.0,-4.3,1.65), (.42,0,1.24))
    p = s.part
    p("Floor",(0,0,-.06),(9,12,.12),(.34,.38,.40))
    # Two actual gaps in a partition: the signed doorway and the bypass on its right.
    for i,(center,width) in enumerate([(-2.6,4.0),(.81,.42),(3.45,2.45)]):
        p(f"Wall/Section{i}",(center,0,1.35),(width,.2,2.7),WHITE)
    p("Wall/Header",(.8,0,2.49),(2.95,.2,.42),WHITE)
    p("Door/Leaf",(0,0,1.13),(1.17,.12,2.26),WOOD)
    p("Door/Handle",(.45,-.11,1.0),(.18,.08,.045),METAL)
    p("Door/Sign",(0,-.085,1.60),(.52,.035,.52),WHITE)
    green = s.group("Door/Permit")
    disk = UsdGeom.Sphere.Define(s.stage,"/World/Door/Permit/Disk")
    disk.CreateRadiusAttr(1)
    disk.AddTranslateOp().Set((0,-.12,1.60))
    disk.AddScaleOp().Set((.16,.015,.16))
    disk.CreateDisplayColorAttr([(0,.67,.02)])
    red = s.group("Door/Prohibit")
    for i,angle in enumerate((-45,45)):
        p(f"Door/Prohibit/Stroke{i}",(0,-.12,1.60),(.075,.025,.38),(.8,.015,.015),tilt=angle)
    for group,values in [(green,("inherited","invisible","invisible")),
                         (red,("invisible","inherited","invisible"))]:
        attr = group.GetVisibilityAttr()
        attr.Set(values[0])
        for t,v in zip((0,48,96),values):
            attr.Set(v,t)
    p("RearWall",(0,4.6,1.35),(9,.12,2.7),(.44,.53,.49))
    return s


def corridor():
    s = Scene("03_corridor", (.25,-3.7,1.43), (0,.55,.83))
    p = s.part
    p("Floor",(0,1,-.06),(4.9,13,.12),(.36,.39,.40))
    for i,x in enumerate((-2.45,2.45)):
        p(f"Wall/Side{i}",(x,1,1.45),(.12,13,2.9),WHITE)
    p("Wall/End",(0,6.8,1.45),(5,.12,2.9),WHITE)
    p("Destination",(0,6.7,1.15),(1.15,.08,2.3),TEAL)
    for i in range(10):
        p(f"Route/Dash{i}",(0,-3+i*.95,.003),(.06,.43,.006),(.81,.66,.26))
    chair = s.group("Chair")
    p("Chair/Seat",(0,0,.49),(.55,.55,.09),TEAL)
    p("Chair/Back",(0,.25,.80),(.55,.075,.55),TEAL)
    for i,(x,y) in enumerate([(x,y) for x in (-.22,.22) for y in (-.22,.22)]):
        p(f"Chair/Leg{i}",(x,y,.225),(.045,.045,.45),METAL)
    slide(chair,(-1.79,.25,0),(0,.25,0))
    return s


def verify_camera(path, frames, rgb_dir=None):
    context = omni.usd.get_context()
    if not context.open_stage(str(path)):
        raise RuntimeError(f"Cannot reopen {path}")
    timeline = omni.timeline.get_timeline_interface()
    timeline.pause()
    product = rep.create.render_product("/World/Camera", (640,480))
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach(product)
    images = []
    for frame in frames:
        timeline.set_current_time(frame / 24)
        app.update()
        rep.orchestrator.step(delta_time=0, rt_subframes=8)
        pixels = np.array(rgb.get_data())[:,:,:3]
        if pixels.shape != (480,640,3) or pixels.std() < 2:
            raise RuntimeError(f"Invalid camera frame {path} {frame}")
        image = Image.fromarray(pixels.copy())
        if rgb_dir is not None:
            rgb_dir.mkdir(parents=True, exist_ok=True)
            image.save(rgb_dir / f"frame_{frame:03d}.png")
        images.append(image)
    rgb.detach(product)
    product.destroy()
    if rgb_dir is not None and path.stem == "01_tabletop":
        timeline.set_current_time(0)
        app.update()
        save_wrist_rgbd(context.get_stage(), rgb_dir / "wrist")
    if rgb_dir is not None:
        return
    montage = Image.new("RGB",(480*len(images),360))
    for i,img in enumerate(images):
        montage.paste(img.resize((480,360)),(480*i,0))
    montage.save(path.with_suffix(".png"))


try:
    ROOT.mkdir(exist_ok=True)
    for factory, frames in [(shelf,(0,72)), (doorway,(0,60,108)), (corridor,(0,72)), (drawer,(0,))]:
        if args.scene and args.scene != factory.__name__:
            continue
        scene = factory()
        if args.capture_existing:
            verify_camera(scene.path, frames, args.capture_existing / factory.__name__)
        else:
            scene.stage.GetRootLayer().Export(str(scene.path))
            verify_camera(scene.path, frames)
finally:
    app.close()
