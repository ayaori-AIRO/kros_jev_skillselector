"""Known geometry and deterministic drawer skill preconditions, in world metres."""
import copy
import math

SCENE_NAME = "04_drawer_v2"
TABLE = .70
BASE = (-.34, -.50, TABLE)
HOME_Q = (32, -24, 0, -90, 0, 66, 0)
DRAWERS = {"drawer_1": .875, "drawer_2": .714}  # bottom heights; numbered from the top
FRONT = .025
TRAVEL = .215
BOX = (.045, .045, .105)
BLOCK = (.040, .045, .055)
OBSTACLE = (.13, -.12, TABLE + BOX[2]/2)
PARK = (.255, -.29, TABLE + BOX[2]/2)
PICKUP = (.18, -.28, 1.03)
SKILLS = {
    "move_to": "Move the gripper to a named target, carrying the held item.",
    "grasp": "Grasp the loose object at the gripper; no automatic lift.",
    "release": "Put the held item down at the current supported location.",
    "open": "Pull the specified drawer open at its handle, with an empty gripper.",
    "close": "Push the specified drawer shut at its handle, with an empty gripper.",
    "done": "Declare that the requested block is held and retrieved outside its drawer.",
    "give_up": "Stop when the goal cannot be achieved.",
}
TARGETS = [*DRAWERS, "obstacle", "block", "parking", "pickup"]
ACTIONS = [f"move_to({name})" for name in TARGETS] + [
    f"{skill}({name})" for skill in ("open","close") for name in DRAWERS
] + ["grasp()", "release()", "done", "give_up"]


def drawer_handle(name, offset):
    return (.05, FRONT-.060-offset, DRAWERS[name]+.091)


def seated_block(offset):
    return (.05, FRONT+.108-offset, DRAWERS["drawer_2"]+.012+BLOCK[2]/2)


class World:
    def __init__(self, home):
        self.drawers = dict.fromkeys(DRAWERS, 0.)
        self.items = {"obstacle":OBSTACLE, "block":seated_block(0)}
        self.tcp = tuple(home)
        self.at = "home"
        self.held = None
        self.in_drawer = True
        self.finished = False

    def blocked(self, name):
        x,y,z = self.items["obstacle"]
        return (abs(x-.05)<.19+BOX[0]/2 and FRONT-TRAVEL-BOX[1]/2 < y < FRONT+BOX[1]/2
                and z+BOX[2]/2 > DRAWERS[name] and z-BOX[2]/2 < DRAWERS[name]+.14)

    def goal(self):
        return (self.held=="block" and not self.in_drawer and self.tcp[1]<FRONT-.04
                and self.tcp[2]-BLOCK[2]/2 > DRAWERS["drawer_2"]+.145)

    def positions(self):
        return {**self.items, **{n:drawer_handle(n,d) for n,d in self.drawers.items()},
                "parking":PARK, "pickup":PICKUP}

    def observe(self):
        return copy.deepcopy(dict(positions_m=self.positions(), gripper_at=self.at, gripper_xyz=self.tcp,
            held=self.held, block_inside="drawer_2" if self.in_drawer else None,
            drawers={n:{"open":v>0,"sweep_blocked":self.blocked(n)} for n,v in self.drawers.items()},
            goal_satisfied=self.goal()))

    def step(self, action):
        """Return accepted skill waypoints. On precondition failure, raise before updating state."""
        def pose(point, jaw=None):
            self.tcp = tuple(point)
            if self.held:
                self.items[self.held] = self.tcp
            return dict(tcp=self.tcp, items=self.items.copy(), drawers=self.drawers.copy(),
                        jaw=jaw if jaw is not None else ((BLOCK if self.held=="block" else BOX)[0]/2 if self.held else .037))

        if action not in ACTIONS:
            raise ValueError("Unknown skill or target")
        if action in ("done","give_up"):
            if action=="done" and not self.goal():
                raise ValueError("Block must be held and lifted outside drawer_2 before done")
            self.finished=True
            return []
        verb,name = action[:-1].split("(")
        if verb=="move_to":
            if name=="block" and self.in_drawer and self.drawers["drawer_2"]==0:
                raise ValueError("Closed drawer prevents access to block")
            if name==self.held:
                raise ValueError("Object is already held")
            if self.held and name in self.items:
                raise ValueError("Destination is occupied by another object")
            dest=self.positions()[name]
            if name=="parking" and self.held=="block":
                dest=(*PARK[:2], TABLE+BLOCK[2]/2)
            if name=="parking" and self.held and any(
                    item!=self.held and math.dist(pos[:2], PARK[:2])<.05 for item,pos in self.items.items()):
                raise ValueError("Parking site is occupied")
            if self.at==name:
                return []
            way=[]
            x,y,z=self.tcp
            if self.at in DRAWERS:
                way.append(pose((x,y-.055,z)))
            if self.held=="block" and self.in_drawer and name=="pickup":
                # Lift above the drawer front, withdraw, then carry to the pickup pose.
                lift_z=DRAWERS["drawer_2"]+.14+BLOCK[2]/2+.025
                way.append(pose((x,y,lift_z)))
                way.append(pose((x,FRONT-TRAVEL-.08,lift_z)))
                way.append(pose(dest))
                self.in_drawer=False
                self.at=name
                return way
            clear=max(self.tcp[2],dest[2]+.065,1.03)
            way.append(pose((*self.tcp[:2],clear)))
            if self.held=="block":
                self.in_drawer=False
            if name in DRAWERS:
                way.extend([pose((dest[0],dest[1]-.055,clear)),pose((dest[0],dest[1]-.055,dest[2]))])
            else:
                way.append(pose((*dest[:2],clear)))
            way.append(pose(dest))
            self.at=name
            return way
        if verb=="grasp":
            if self.held or self.at not in self.items or math.dist(self.tcp,self.items[self.at])>.006:
                raise ValueError("Move an empty gripper to a loose object first")
            self.held=self.at
            return [pose(self.tcp)]
        if verb=="release":
            if not self.held:
                raise ValueError("The gripper is empty")
            height = BLOCK[2] if self.held=="block" else BOX[2]
            on_table = abs(self.tcp[2]-height/2-TABLE)<.002
            on_tray = (self.held=="block" and self.drawers["drawer_2"]>0 and
                       math.dist(self.tcp,seated_block(self.drawers["drawer_2"]))<.006)
            if not (on_table or on_tray):
                raise ValueError("Move to a supported placement pose before release")
            self.in_drawer = on_tray if self.held=="block" else self.in_drawer
            self.held=None
            return [pose(self.tcp)]
        opening=verb=="open"
        if self.held or self.at!=name:
            raise ValueError("Move the empty gripper to this drawer handle first")
        if self.blocked(name):
            raise ValueError("Obstacle intersects this drawer's swept volume")
        if opening==(self.drawers[name]>0):
            raise ValueError("Drawer is already in the requested state")
        way=[pose(self.tcp,.016)]
        self.drawers[name]=TRAVEL if opening else 0.
        if name=="drawer_2" and self.in_drawer:
            self.items["block"]=seated_block(self.drawers[name])
        way.append(pose(drawer_handle(name,self.drawers[name]),.016))
        way.append(pose(self.tcp))
        return way
