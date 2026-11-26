import json

import numpy as np
import omni.replicator.core as rep
from PIL import Image
from pxr import UsdGeom


def save_wrist_rgbd(stage, out):
    camera = next(p for p in stage.Traverse() if p.GetName() == "WristDepthCamera")
    product = rep.create.render_product(str(camera.GetPath()), (640, 480))
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    depth = rep.AnnotatorRegistry.get_annotator("distance_to_image_plane")
    rgb.attach(product)
    depth.attach(product)
    rep.orchestrator.step(delta_time=0, rt_subframes=8)
    meters = np.array(depth.get_data(), dtype=np.float32).reshape(480, 640)
    frame = np.array(rgb.get_data())[:, :, :3]
    valid = np.isfinite(meters) & (meters > 0)
    if not valid.any() or frame.shape != (480, 640, 3):
        raise RuntimeError("Wrist RGB-D capture failed")
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(frame).save(out / "rgb.png")
    np.save(out / "depth_m.npy", meters)
    lens = UsdGeom.Camera(camera)
    calibration = {
        "fx": 640 * lens.GetFocalLengthAttr().Get() / lens.GetHorizontalApertureAttr().Get(),
        "fy": 480 * lens.GetFocalLengthAttr().Get() / lens.GetVerticalApertureAttr().Get(),
        "camera_to_world": np.asarray(UsdGeom.XformCache().GetLocalToWorldTransform(camera)).T.tolist(),
    }
    (out / "camera.json").write_text(json.dumps(calibration))

    rgb.detach(product)
    depth.detach(product)
    product.destroy()
