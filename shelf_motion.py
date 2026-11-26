"""Run the shelf obstacle decision in PhysX and save its observed motion as USD."""
import argparse
import os
from pathlib import Path

from isaacsim import SimulationApp

parser = argparse.ArgumentParser()
parser.add_argument("decision", choices=["move", "hold", "interactive"])
parser.add_argument("output", type=Path)
args, _ = parser.parse_known_args()
interactive = args.decision == "interactive"
config = {"headless": not interactive}
if interactive:
    config.update(width=640, height=480, multi_gpu=False, limit_cpu_threads=4,
                  renderer="RaytracedLighting")
app = SimulationApp(config)
import numpy as np
import omni.usd
import omni.physx
import omni.physics.tensors as tensors
from pxr import Gf, Usd, UsdGeom, UsdPhysics
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares

source = Path(__file__).resolve().parent / "scenes/01_tabletop.usda"
context = omni.usd.get_context()
assert context.open_stage(str(source))
stage = context.get_stage()
if interactive:
    from omni.kit.viewport.utility import get_active_viewport
    from shelf_camera import save_wrist_rgbd
    app.update()
    get_active_viewport().camera_path = "/World/Camera"
    folder = args.output.parent
    save_wrist_rgbd(stage, folder/"shelf/wrist")
    (folder/"viewer.ready").touch()
    while app.is_running() and not (folder/"motion.command").exists():
        app.update()
    if not app.is_running():
        raise SystemExit("Isaac Sim 창이 닫혔습니다.")
    args.decision = (folder/"motion.command").read_text().strip()
    if args.decision not in ("move", "hold"):
        raise ValueError("Invalid motion command")
root = next(p for p in stage.Traverse() if p.HasAPI(UsdPhysics.ArticulationRootAPI))
physics = omni.physx.get_physx_simulation_interface()
physics.attach_stage(context.get_stage_id())
dt = 1/120
physics.simulate(dt, 0)
physics.fetch_results()
sim = tensors.create_simulation_view("numpy", context.get_stage_id())
arm = sim.create_articulation_view(str(root.GetPath()))
box = sim.create_rigid_body_view("/World/CardboardBox")
block = sim.create_rigid_body_view("/World/TargetBlock")
index = np.array([0], dtype=np.uint32)
meta = arm.shared_metatype
hand = list(meta.link_names).index("panda_hand")
names = list(meta.dof_names)
joint_ids = [names.index(f"panda_joint{i}") for i in range(1,8)]
finger_ids = [names.index(f"panda_finger_joint{i}") for i in (1,2)]
records = []
step = 0
stiffness = arm.get_dof_stiffnesses().copy()
damping = arm.get_dof_dampings().copy()
stiffness[0,joint_ids] = 2200
damping[0,joint_ids] = 100
arm.set_dof_stiffnesses(stiffness,index)
arm.set_dof_dampings(damping,index)

def advance():
    global step
    physics.simulate(dt, step*dt)
    physics.fetch_results()
    if step % 5 == 0:
        if interactive:
            app.update()
        records.append((arm.get_dof_positions()[0].copy(), box.get_transforms()[0].copy(),
                        block.get_transforms()[0].copy()))
    step += 1

def transform(prim):
    return np.asarray(UsdGeom.Xformable(prim).GetLocalTransformation()).T.copy()

joints = [stage.GetPrimAtPath("/World/Panda/Physics/panda_joint"+str(i)) for i in range(1,8)]
links = [stage.GetPrimAtPath(j.GetRelationship("physics:body1").GetTargets()[0]) for j in joints]
origins = []
for j,link in zip(joints,links):
    origin = transform(link)
    quat = j.GetAttribute("physics:localRot0").Get()
    origin[:3,:3] = Rotation.from_quat([*quat.GetImaginary(),quat.GetReal()]).as_matrix()
    origins.append(origin)
cache = UsdGeom.XformCache()
base_pose = np.asarray(cache.GetLocalToWorldTransform(root)).T
hand_stage = next(p for p in stage.Traverse() if p.GetName()=="panda_hand")
hand_offset = (np.linalg.inv(np.asarray(cache.GetLocalToWorldTransform(links[-1])).T)
               @ np.asarray(cache.GetLocalToWorldTransform(hand_stage)).T)
tool = np.eye(4)
tool[2,3] = .103
hand_offset = hand_offset @ tool
desired = Rotation.from_euler("x", -150, degrees=True)
limits = arm.get_dof_limits()[0,joint_ids,:]
previous = arm.get_dof_positions()[0,joint_ids].astype(float)

def forward(q):
    mat = base_pose.copy()
    for origin,angle in zip(origins,q):
        c,s = np.cos(angle),np.sin(angle)
        mat = mat @ origin @ np.array([[c,-s,0,0],[s,c,0,0],[0,0,1,0],[0,0,0,1]])
    return mat @ hand_offset

def drive(goal, opening, count):
    global previous
    def residual(q):
        pose = forward(q)
        attitude = (desired * Rotation.from_matrix(pose[:3,:3]).inv()).as_rotvec()
        return np.r_[goal-pose[:3,3], .25*attitude]
    result = least_squares(residual, np.clip(previous,*limits.T), bounds=tuple(limits.T))
    if np.linalg.norm(residual(result.x)[:3]) > .018:
        raise RuntimeError(f"Unreachable tab waypoint {goal}, residual {residual(result.x)}")
    initial = arm.get_dof_position_targets().copy()
    for f in np.linspace(0,1,count):
        q = initial.copy()
        q[0,joint_ids] = initial[0,joint_ids]*(1-f) + result.x*f
        q[0,finger_ids] = initial[0,finger_ids]*(1-f) + opening*f
        arm.set_dof_position_targets(q,index)
        advance()
    previous = result.x
    pose = arm.get_link_transforms()[0,hand]
    actual = pose[:3]+Rotation.from_quat(pose[3:]).apply([0,0,.103])
    if count>100:
        print("TCP",actual,"goal",goal,"box",box.get_transforms()[0,:3],flush=True)
    return np.linalg.norm(actual-goal)

def replay():
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    replay_stage = Usd.Stage.CreateNew(str(output))
    replay_stage.GetRootLayer().subLayerPaths = [os.path.relpath(source, output.parent)]
    for p in replay_stage.Traverse():
        if p.HasAPI(UsdPhysics.RigidBodyAPI):
            UsdPhysics.RigidBodyAPI(p).CreateRigidBodyEnabledAttr(False)
        if p.IsA(UsdPhysics.Joint):
            UsdPhysics.Joint(p).CreateJointEnabledAttr(False)
    joints = {p.GetName():p for p in replay_stage.Traverse() if p.IsA(UsdPhysics.Joint)}
    local = []
    for name in names:
        j = joints[name]
        child = replay_stage.GetPrimAtPath(j.GetRelationship("physics:body1").GetTargets()[0])
        local.append((child, j))
    for t,(q,b,target) in enumerate(records):
        for i,(link,joint) in enumerate(local):
            if joint.IsA(UsdPhysics.RevoluteJoint):
                basis = joint.GetAttribute("physics:localRot0").Get()
                angle = Gf.Rotation(Gf.Vec3d(0,0,1), float(np.degrees(q[i])))
                link.GetAttribute("xformOp:orient").Set(basis * Gf.Quatf(angle.GetQuat()), t)
            else:
                attr = link.GetAttribute("xformOp:translate")
                base = attr.Get()
                sign = 1 if joint.GetName().endswith("1") else -1
                attr.Set(base+Gf.Vec3d(0,sign*float(q[i]),0),t)
        for path,pose in [("/World/CardboardBox",b),("/World/TargetBlock",target)]:
            geom = UsdGeom.Xformable(replay_stage.GetPrimAtPath(path))
            ops = geom.GetOrderedXformOps()
            ops[0].Set(Gf.Vec3d(*map(float,pose[:3])),t)
            orient = next((op for op in ops if op.GetOpType()==UsdGeom.XformOp.TypeOrient),None)
            if orient is None:
                orient = geom.AddOrientOp()
                geom.SetXformOpOrder([ops[0],orient,*ops[1:]])
            orient.Set(Gf.Quatf(float(pose[6]),Gf.Vec3f(*map(float,pose[3:6]))),t)
    replay_stage.SetStartTimeCode(0)
    replay_stage.SetEndTimeCode(len(records)-1)
    replay_stage.SetTimeCodesPerSecond(24)
    replay_stage.GetRootLayer().Save()

def main():
    for _ in range(60):
        advance()
    start = box.get_transforms()[0,:3].copy()
    if args.decision == "move":
        # Physics contact on the box's 32 mm wide tab; the box pose is never commanded.
        grip = start + [-.09,-.09,.251]
        for delta,opening,count in [
            ([0,-.025,.07],.005,240), ([0,0,0],.005,220),
            ([0,0,0],.005,60),
        ]:
            error = drive(grip + delta, opening, count)
            print("grip error (m)",error,flush=True)
        for lateral in np.linspace(0,-.33,45):
            drive(grip + [lateral,0,.006],.005,14)
        drive(grip + [-.33,0,.006],.039,120)
        drive(grip + [-.33,-.04,.09],.039,200)
    for _ in range(80):
        advance()
    end = box.get_transforms()[0,:3].copy()
    replay()
    print("Box displacement (m):",end-start,flush=True)
    if args.decision == "move" and not (end[0] < start[0]-.12 and abs(end[2]-start[2])<.06):
        raise RuntimeError("Box clearance was not achieved")
    if args.decision == "hold" and np.linalg.norm(end-start)>.01:
        raise RuntimeError("Box did not remain stationary")

try:
    main()
    print("MOTION_OK", flush=True)
    if interactive:
        physics.detach_stage()
        from shelf_replay import play
        play(app, args.output)
except Exception:
    import traceback
    traceback.print_exc()
    app.close()
    raise SystemExit(1)
app.close()
