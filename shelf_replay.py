"""Open a recorded shelf run in Isaac Sim and play it from the overview camera."""
import argparse
from pathlib import Path

def play(app, result):
    import omni.timeline
    import omni.usd
    from omni.kit.viewport.utility import get_active_viewport
    from pxr import UsdGeom
    ctx = omni.usd.get_context()
    if not ctx.open_stage(str(result)):
        raise RuntimeError(f"Cannot open {result}")
    app.update()
    viewport = get_active_viewport()
    stage = ctx.get_stage()
    if stage.GetPrimAtPath("/World/drawer_2"):
        from drawer_viewport import DrawerViewport
        DrawerViewport().show(stage)
    else:
        viewport.camera_path = "/World/Camera"
    hand = next(p for p in stage.Traverse() if p.GetName() == "panda_hand")
    timeline = omni.timeline.get_timeline_interface()
    rate = stage.GetTimeCodesPerSecond()
    timeline.set_start_time(stage.GetStartTimeCode()/rate)
    timeline.set_end_time(stage.GetEndTimeCode()/rate)
    timeline.set_current_time(stage.GetStartTimeCode()/rate)
    timeline.set_looping(True)
    timeline.play()
    initial = UsdGeom.XformCache(stage.GetStartTimeCode()).GetLocalToWorldTransform(hand).ExtractTranslation()
    reported = False
    while app.is_running():
        app.update()
        if not reported:
            frame = timeline.get_current_time()*rate
            current = UsdGeom.XformCache(frame).GetLocalToWorldTransform(hand).ExtractTranslation()
            if (current-initial).GetLength() > .04:
                print(f"재생 확인: {frame:.1f} 프레임, 손목 이동 {(current-initial).GetLength():.3f} m", flush=True)
                reported = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("result", type=Path)
    args, _ = parser.parse_known_args()
    result = args.result.resolve(strict=True)
    from isaacsim import SimulationApp
    app = SimulationApp({"headless": False, "width": 800, "height": 600})
    try:
        play(app, result)
    finally:
        app.close()
