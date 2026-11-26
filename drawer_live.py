"""Display the current skill in the active Kit stage and keep rendering during API calls."""
from concurrent.futures import ThreadPoolExecutor
import time
from isaacsim import SimulationApp


class Live:
    def __init__(self):
        self.app = SimulationApp({"headless":False,"width":1280,"height":720,"anti_aliasing":4,
                                  "window_width":1140,"window_height":720})
        import carb
        import omni.timeline
        import omni.ui as ui
        import omni.usd
        settings=carb.settings.get_settings()
        settings.set_bool("/rtx/post/motionblur/enabled",False)
        self.timeline = omni.timeline.get_timeline_interface()
        self.ctx = omni.usd.get_context()
        from drawer_viewport import DrawerViewport
        self.view = DrawerViewport()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.window = ui.Window("Live drawer experiment",width=340,height=115)
        with self.window.frame:
            with ui.VStack():
                self.selector = ui.Label("GPT planner")
                self.skill = ui.Label("Opening scene...")
                ui.Button("Reset view", clicked_fn=self.view.reset)

    def tick(self):
        if not self.app.is_running():
            raise InterruptedError("Isaac Sim closed")
        self.app.update()

    def wait(self, seconds):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            self.tick()
            time.sleep(.005)

    def status(self, selector, skill):
        self.selector.text = selector
        self.skill.text = skill
        self.tick()

    def open_stage(self, path):
        self.view.remember()
        self.timeline.stop()
        if not self.ctx.open_stage(str(path)):
            raise RuntimeError(f"Cannot open {path}")
        self.tick()
        while self.ctx.get_stage_loading_status()[2] > 0:
            self.tick()
        from pxr import Sdf, Usd
        stage=self.ctx.get_stage()
        # Read the recorded poses without the viewport's stronger session opinions.
        self.animation=Usd.Stage.Open(stage.GetRootLayer(), Sdf.Layer.CreateAnonymous())
        self.pose_attrs=[
            (attr, stage.GetAttributeAtPath(attr.GetPath()))
            for prim in self.animation.Traverse() for attr in prim.GetAttributes()
            if attr.GetName().startswith("xformOp:") and attr.GetNumTimeSamples()
        ]
        self.display_stage=stage
        self.display_frame(0)
        self.view.show(stage)
        from omni.kit.viewport.utility import get_active_viewport
        viewport=get_active_viewport()
        viewport.resolution_scale=1.0
        viewport.resolution=(1280,720)
        self.timeline.pause()
        self.timeline.set_end_time(3600)
        self.timeline.set_current_time(0)
        self.tick()
        return self.ctx.get_stage()

    def call(self, fn, *args):
        future = self.worker.submit(fn,*args)
        while not future.done():
            self.wait(.03)
        return future.result()

    def display_frame(self, frame):
        from pxr import Sdf, Usd
        # Present a single complete pose. Rendering nested, disabled rigid-body
        # links by timeline scrubbing alone can leave their meshes one skill behind.
        pose=[(dst,src.Get(frame)) for src,dst in self.pose_attrs]
        with Usd.EditContext(self.display_stage,self.display_stage.GetSessionLayer()):
            with Sdf.ChangeBlock():
                for attr,value in pose:
                    attr.Set(value)

    def motion(self, start, end):
        # Only the currently selected skill has been authored on this active stage.
        deadline = time.monotonic()
        for frame in range(start+1,end+1):
            self.timeline.set_current_time(frame/24)
            self.display_frame(frame)
            self.tick()
            deadline += 1/24
            time.sleep(max(0,deadline-time.monotonic()))

    def close(self):
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.app.close()
