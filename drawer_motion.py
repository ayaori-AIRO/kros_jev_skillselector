"""Kinematic Isaac Sim replay of approved skills with an ideal rigid grasp."""
import copy
import json
import os
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation, Slerp
from pxr import Gf, Sdf, Usd, UsdGeom

from drawer_world import SCENE_NAME, BASE, HOME_Q, World

SCENES=Path(__file__).resolve().parent/"scenes"


class Executor:
    def __init__(self, output, open_stage=None):
        self.output=Path(output).resolve()
        self.stage=Usd.Stage.CreateNew(str(self.output))
        self.stage.GetRootLayer().subLayerPaths=[os.path.relpath(SCENES/(SCENE_NAME+".usda"),self.output.parent)]
        # Stage metrics are only composed from the root and session layers in USD.
        UsdGeom.SetStageMetersPerUnit(self.stage,1)
        UsdGeom.SetStageUpAxis(self.stage,UsdGeom.Tokens.z)
        self.stage.SetDefaultPrim(self.stage.GetPrimAtPath("/World"))
        base_settings=self.stage.GetLayerStack()[-1].customLayerData["cameraSettings"].copy()
        base_settings["boundCamera"]="/OmniverseKit_Persp"
        self.stage.GetRootLayer().customLayerData={"cameraSettings":base_settings}
        chain=json.loads((SCENES/"assets/drawer_chain.json").read_text())
        self.joints=chain["joints"]
        self.tool=np.array(chain["tool"])
        self.bases=Rotation.from_quat([j["quat"] for j in self.joints])
        self.limits=np.radians([j["limits"] for j in self.joints]).T
        self.origins=[]
        for j,r in zip(self.joints,self.bases):
            m=np.eye(4); m[:3,:3]=r.as_matrix(); m[:3,3]=j["origin"]
            self.origins.append(m)
        self.q=np.radians(HOME_Q)
        self.frame=0
        self.world=World(self.fk(self.q)[:3,3])
        self.jaw=.037
        self.attachment=None
        self.item_rotation={}
        self.rest_offset={}
        self.orient_ops={}
        self.last_item_sample={}
        for name in self.world.items:
            obj=UsdGeom.Xformable(self.stage.GetPrimAtPath("/World/"+name))
            translate,scale=obj.GetOrderedXformOps()
            orient=obj.AddOrientOp()
            obj.SetXformOpOrder([translate,orient,scale])
            orient.Set(Gf.Quatf(1))
            # Seed animation before Hydra first sees the object. Switching a static
            # instance to a time-varying transform during grasp can drop a render frame.
            for frame in (0,1):
                translate.Set(translate.Get(),frame)
                orient.Set(Gf.Quatf(1),frame)
            self.orient_ops[name]=orient
            self.item_rotation[name]=Rotation.identity()
            self.rest_offset[name]=np.zeros(3)
        self.fingers=[p for p in self.stage.Traverse() if p.GetName() in ("panda_leftfinger","panda_rightfinger")
                      and p.HasAttribute("xformOp:translate")]
        self.record(self.q,self.world.items,self.world.drawers,self.jaw)

        if open_stage:
            self.stage.GetRootLayer().Save()
            open_stage(self.output)

    def fk(self,q,with_jacobian=False):
        m=np.eye(4);m[:3,3]=BASE
        axes=[]
        positions=[]
        for origin,angle in zip(self.origins,q):
            c,s=np.cos(angle),np.sin(angle)
            m=m@origin
            if with_jacobian:
                axes.append(m[:3,2])
                positions.append(m[:3,3])
            m=m@np.array([[c,-s,0,0],[s,c,0,0],[0,0,1,0],[0,0,0,1]])
        tool=m@self.tool
        if with_jacobian:
            linear=np.cross(axes,tool[:3,3]-positions)
            return tool,np.vstack((linear.T,np.asarray(axes).T))
        return tool

    def solve(self,tcp,seed,desired):
        # Consecutive samples are close. Use the arm's geometric Jacobian before
        # falling back to the bounded solver for difficult configurations.
        q=seed.copy()
        for _ in range(8):
            pose,jac=self.fk(q,with_jacobian=True)
            translation=tcp-pose[:3,3]
            rotation=(desired*Rotation.from_matrix(pose[:3,:3]).inv()).as_rotvec()
            if np.linalg.norm(translation)<2e-5 and np.linalg.norm(rotation)<2e-4:
                return q
            error=np.concatenate((translation,rotation))
            delta=jac.T@np.linalg.solve(jac@jac.T+0.0001*np.eye(6),error)
            q=q+delta/max(1.,np.max(np.abs(delta))/.15)
            if np.any(q<self.limits[0]) or np.any(q>self.limits[1]):
                break

        def residual(q):
            m=self.fk(q)
            return np.r_[m[:3,3]-tcp,.18*(Rotation.from_matrix(m[:3,:3])*desired.inv()).as_rotvec()]
        r=least_squares(residual,seed,bounds=tuple(self.limits),max_nfev=90)
        err=residual(r.x)
        if np.linalg.norm(err[:3])>.006 or np.linalg.norm(err[3:])>.035:
            raise ValueError(f"IK could not reach {np.round(tcp,3).tolist()}; tool error {np.linalg.norm(err[:3]):.3f} m")
        return r.x

    def record(self,q,items,drawers,jaw):
        for j,b,a in zip(self.joints,self.bases,q):
            x,y,z,w=(b*Rotation.from_rotvec([0,0,a])).as_quat()
            self.stage.GetPrimAtPath(j["path"]).GetAttribute("xformOp:orient").Set(
                Gf.Quatf(float(w),Gf.Vec3f(float(x),float(y),float(z))),self.frame)
        for p in self.fingers:
            attr=p.GetAttribute("xformOp:translate")
            direction=1 if p.GetName()=="panda_leftfinger" else -1
            attr.Set(attr.Get()+Gf.Vec3d(0,direction*jaw,0),self.frame)
        for name,pos in items.items():
            center=np.asarray(pos)+self.rest_offset[name]
            if self.attachment and self.attachment[0]==name:
                pose=self.fk(q)@self.attachment[1]
                center=pose[:3,3]
                self.item_rotation[name]=Rotation.from_matrix(pose[:3,:3])
            x,y,z,w=self.item_rotation[name].as_quat()
            rotation=Gf.Quatf(float(w),Gf.Vec3f(float(x),float(y),float(z)))
            position=Gf.Vec3d(*map(float,center))
            previous=self.last_item_sample.get(name)
            if previous and Gf.IsClose(previous[1],position,1e-9) and abs(Gf.Dot(previous[2],rotation))>1-1e-8:
                # Keep the last stationary frame for USD interpolation at the next move.
                self.last_item_sample[name]=(self.frame,previous[1],previous[2])
                continue
            translate=self.stage.GetPrimAtPath("/World/"+name).GetAttribute("xformOp:translate")
            orient=self.orient_ops[name]
            with Sdf.ChangeBlock():
                if previous:
                    t,old_position,old_rotation=previous
                    translate.Set(old_position,t)
                    orient.Set(old_rotation,t)
                translate.Set(position,self.frame)
                orient.Set(rotation,self.frame)
            self.last_item_sample[name]=(self.frame,position,rotation)
        for name,offset in drawers.items():
            self.stage.GetPrimAtPath("/World/"+name).GetAttribute("xformOp:translate").Set(
                Gf.Vec3d(0,-offset,0),self.frame)

    def apply(self,action,show_motion=None):
        trial=copy.deepcopy(self.world)
        points=trial.step(action)
        pos=np.asarray(self.world.tcp)
        items=self.world.items
        drawers=self.world.drawers
        q=self.q
        jaw=self.jaw
        samples=[]
        # Approach from the cabinet front with both finger pads at equal height.
        grasp_rotation = Rotation.from_euler("x",-153,degrees=True) * Rotation.from_euler("z",90,degrees=True)
        for pt in points:
            dest=np.array(pt["tcp"])
            start_rotation = Rotation.from_matrix(self.fk(q)[:3,:3])
            angle = (start_rotation.inv()*grasp_rotation).magnitude()
            rotations = Slerp([0,1],Rotation.concatenate([start_rotation,grasp_rotation]))
            distance = np.linalg.norm(dest-pos)
            # Samples are two video frames apart. Slow down the final approach and jaw closure.
            speed = .14 if distance<.12 or trial.held else .23
            duration = max(distance/speed,abs(pt["jaw"]-jaw)/.028,angle/1.2)
            if duration<.001:
                continue
            n=max(2,int(np.ceil(duration*12)))
            for i in range(1,n+1):
                f=i/n
                f=f*f*(3-2*f)
                if distance>.00001 or angle>.001:
                    q=self.solve(pos+(dest-pos)*f,q,rotations([f])[0])
                coords={k:np.asarray(v)*(1-f)+np.asarray(pt["items"][k])*f for k,v in items.items()}
                offsets={k:v*(1-f)+pt["drawers"][k]*f for k,v in drawers.items()}
                samples.append((q,coords,offsets,jaw*(1-f)+pt["jaw"]*f))
            pos,items,drawers,jaw=dest,pt["items"],pt["drawers"],pt["jaw"]
        if action=="release()":
            name,relative=self.attachment
            center=(self.fk(self.q)@relative)[:3,3]
            self.rest_offset[name]=center-np.asarray(self.world.items[name])
            self.attachment=None
        start_frame=self.frame
        previous_q=self.q
        for sample in samples:
            # Slow the timeline where a short tool move rotates the elbow quickly.
            # USD interpolates each joint between the two poses.
            angle_change=np.max(np.abs(sample[0]-previous_q))
            self.frame+=max(2,int(np.ceil(angle_change/np.deg2rad(2.5))))
            previous_q=sample[0]
            self.record(*sample)
        if action=="grasp()":
            name=trial.held
            object_pose=np.eye(4)
            object_pose[:3,:3]=self.item_rotation[name].as_matrix()
            object_pose[:3,3]=np.asarray(trial.items[name])+self.rest_offset[name]
            self.attachment=(name,np.linalg.solve(self.fk(q),object_pose))
        self.q,self.jaw,self.world=q,jaw,trial
        if show_motion and self.frame>start_frame:
            show_motion(start_frame,self.frame)

    def save(self):
        self.stage.SetStartTimeCode(0)
        self.stage.SetEndTimeCode(max(24,self.frame))
        self.stage.SetTimeCodesPerSecond(24)
        self.stage.GetRootLayer().Save()

    def verified_goal(self):
        block=self.stage.GetPrimAtPath("/World/block")
        xyz=np.array(UsdGeom.Xformable(block).GetLocalTransformation(self.frame).ExtractTranslation())
        hand=next(p for p in self.stage.Traverse() if p.GetName()=="panda_hand")
        matrix=UsdGeom.XformCache(self.frame).GetLocalToWorldTransform(hand)
        tip=np.array(matrix.Transform(Gf.Vec3d(0,0,.103)))
        return bool(self.world.goal() and np.linalg.norm(xyz-tip)<.007)
