"""Free navigation around the drawer, independent of the saved observation camera."""
from pxr import Gf, Usd, UsdGeom

PERSPECTIVE = "/OmniverseKit_Persp"


class DrawerViewport:
    def __init__(self):
        self.pose = None
        self.stage = None

    def remember(self):
        from omni.kit.viewport.utility import get_active_viewport
        from omni.kit.viewport.utility.camera_state import ViewportCameraState
        viewport = get_active_viewport()
        if self.stage and viewport and viewport.stage == self.stage and str(viewport.camera_path) == PERSPECTIVE:
            camera = ViewportCameraState(PERSPECTIVE, viewport)
            self.pose = (camera.position_world, camera.target_world)

    def show(self, stage):
        from omni.kit.viewport.utility import get_active_viewport
        from omni.kit.viewport.utility.camera_state import ViewportCameraState
        viewport = get_active_viewport()
        if not viewport or not stage:
            return
        self.stage = stage
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            # Older run files omitted stage-level metadata on their root layer.
            UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
            UsdGeom.SetStageMetersPerUnit(stage, 1)
            viewport.camera_path = PERSPECTIVE
            camera = ViewportCameraState(PERSPECTIVE, viewport)
            settings = next(layer.customLayerData["cameraSettings"]["Perspective"]
                            for layer in reversed(stage.GetLayerStack())
                            if "Perspective" in layer.customLayerData.get("cameraSettings", {})
                            and layer != stage.GetSessionLayer())
            eye,target = self.pose or (settings["position"],settings["target"])
            camera.set_position_world(Gf.Vec3d(eye), False)
            camera.set_target_world(Gf.Vec3d(target), True)
            reference = UsdGeom.Camera(stage.GetPrimAtPath("/World/Camera"))
            camera.usd_camera.GetFocalLengthAttr().Set(reference.GetFocalLengthAttr().Get())
            camera.usd_camera.GetHorizontalApertureAttr().Set(reference.GetHorizontalApertureAttr().Get())
            camera.usd_camera.GetClippingRangeAttr().Set(Gf.Vec2f(.01,100))

    def reset(self):
        self.pose = None
        if self.stage:
            self.show(self.stage)
