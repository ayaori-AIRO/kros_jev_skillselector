"""Build the known-pose drawer fixture; export the actual Panda kinematic chain for IK."""
import json
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics
from drawer_world import SCENE_NAME, BASE, HOME_Q, TABLE, FRONT, DRAWERS, BOX, BLOCK, OBSTACLE, PARK, seated_block, drawer_handle


def build(scene_type, root):
    s=scene_type(SCENE_NAME, (1.50,-.65,1.68), (-.03,-.12,.94))
    s.stage.SetMetadataByDictKey("customLayerData","cameraSettings:boundCamera","/OmniverseKit_Persp")
    UsdGeom.Camera(s.stage.GetPrimAtPath("/World/Camera")).CreateClippingRangeAttr(Gf.Vec2f(.01,100))
    wood=(.48,.27,.13)
    white=(.76,.77,.72)
    dark=(.13,.17,.18)
    p=s.part
    p("Floor",(0,0,-.025),(5,5,.05),(.33,.37,.39))
    p("Workbench",(0,-.06,TABLE/2),(1.23,1.18,TABLE),(.36,.39,.39))
    for i,x in enumerate((-.16,.26)):
        p(f"Cabinet/Side{i}",(x,.18,.875),(.018,.32,.35),wood)
    p("Cabinet/Back",(.05,.334,.875),(.428,.012,.35),wood)
    p("Cabinet/Top",(.05,.18,1.053),(.438,.329,.016),wood)
    for name,z in DRAWERS.items():
        s.group(name).AddTranslateOp().Set((0,0,0))
        p(name+"/Front",(.05,FRONT,z+.07),(.394,.014,.14),white)
        p(name+"/Tray",(.05,FRONT+.139,z+.006),(.375,.267,.012),wood)
        p(name+"/Back",(.05,FRONT+.265,z+.042),(.375,.011,.084),wood)
        for i,x in enumerate((-.132,.232)):
            p(name+f"/Side{i}",(x,FRONT+.14,z+.042),(.011,.26,.084),wood)
        hx,hy,hz=drawer_handle(name,0.)
        p(name+"/Knob",(hx,hy,hz),(.032,.026,.032),dark)
        p(name+"/KnobStem",(hx,(hy+FRONT)/2,hz),(.017,FRONT-hy,.017),dark)
    p("obstacle",OBSTACLE,BOX,(.95,.32,.035))
    p("block",seated_block(0),BLOCK,(.025,.27,.78))
    p("ParkingMarker",(PARK[0],PARK[1],TABLE+.0005),(.092,.092,.001),(.09,.48,.36))
    arm=s.group("Panda")
    arm.AddTranslateOp().Set(BASE)
    arm.GetPrim().GetReferences().AddReference("./assets/panda.usdc")

    asset=Usd.Stage.Open(str(root/"assets/panda.usdc"))
    cache=UsdGeom.XformCache()
    def world(prim):
        return np.asarray(cache.GetLocalToWorldTransform(prim)).T.copy()
    chain=[]
    for i in range(1,8):
        joint=asset.GetPrimAtPath(f"/panda/Physics/panda_joint{i}")
        child=asset.GetPrimAtPath(joint.GetRelationship("physics:body1").GetTargets()[0])
        q=joint.GetAttribute("physics:localRot0").Get()
        chain.append(dict(path=str(child.GetPath()).replace("/panda/","/World/Panda/",1),
            origin=list(child.GetAttribute("xformOp:translate").Get()),quat=[*q.GetImaginary(),q.GetReal()],
            limits=[joint.GetAttribute("physics:"+k+"Limit").Get() for k in ("lower","upper")]))
        angle=np.deg2rad(HOME_Q[i-1])/2
        rotation=Gf.Quatf(float(np.cos(angle)),Gf.Vec3f(0,0,float(np.sin(angle))))
        s.stage.OverridePrim(chain[-1]["path"]).CreateAttribute("xformOp:orient", Sdf.ValueTypeNames.Quatf).Set(q*rotation)
    hand=next(p for p in asset.Traverse() if p.GetName()=="panda_hand")
    tip=np.eye(4); tip[2,3]=.103
    tool=np.linalg.inv(world(child))@world(hand)@tip
    (root/"assets/drawer_chain.json").write_text(json.dumps(dict(joints=chain,tool=tool.tolist())))
    # The skill executor animates the articulated links and ideal rigid grasps.
    for prim in asset.Traverse():
        path=str(prim.GetPath()).replace("/panda/","/World/Panda/",1)
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            UsdPhysics.RigidBodyAPI(s.stage.OverridePrim(path)).CreateRigidBodyEnabledAttr(False)
        if prim.IsA(UsdPhysics.Joint):
            UsdPhysics.Joint(s.stage.OverridePrim(path)).CreateJointEnabledAttr(False)
    return s
