"""Play the LLM and Jev trials sequentially in one Isaac Sim viewport."""
import argparse
import json
import time
from pathlib import Path
from drawer_world import SCENE_NAME

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "observations/drawer_runs"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("folder", nargs="?", type=Path, help="Saved trial folder")
parser.add_argument("--selector", choices=["all","both","llm","jev","luna"], default="all")
parser.add_argument("--next", action="store_true", help="Wait for a newly started trial")
args, _ = parser.parse_known_args()
started = time.time()

from isaacsim import SimulationApp
app = SimulationApp({"headless":False,"width":800,"height":480,
                     "window_width":1140,"window_height":720})
import omni.usd
import omni.ui as ui
import omni.timeline
from drawer_viewport import DrawerViewport


def find_run():
    if args.folder:
        return args.folder.resolve()
    for folder in sorted(RUNS.glob("*"),reverse=True):
        if folder.is_dir() and (not args.next or folder.stat().st_mtime>=started):
            return folder
    return None


def main():
    ctx=omni.usd.get_context()
    timeline=omni.timeline.get_timeline_interface()

    view=DrawerViewport()

    def show(path):
        view.remember()
        timeline.stop()
        if not ctx.open_stage(str(path)):
            raise RuntimeError(f"Cannot open {path}")
        app.update()
        view.show(ctx.get_stage())

    show(ROOT/"scenes"/(SCENE_NAME+".usda"))
    order=["llm","jev"] if args.selector=="both" else [args.selector]
    queue=[] if args.selector=="all" else order.copy()
    auto_queue=args.selector=="all"
    window=ui.Window("Drawer replay",width=300,height=110)
    active=None
    def replay(name):
        nonlocal active, auto_queue
        auto_queue=False
        active=None
        queue[:]=[name]
    with window.frame:
        with ui.VStack():
            title=ui.Label("Waiting for skill selections")
            skill=ui.Label("Initial drawer scene")
            with ui.HStack():
                ui.Button("Replay LLM",clicked_fn=lambda:replay("llm"))
                ui.Button("Replay Luna",clicked_fn=lambda:replay("luna"))
                ui.Button("Replay Jev",clicked_fn=lambda:replay("jev"))
                ui.Button("Reset view",clicked_fn=view.reset)
    folder=None
    while app.is_running():
        app.update()
        folder=folder or find_run()
        if auto_queue and folder and (folder/"plan.json").exists():
            plan=json.loads((folder/"plan.json").read_text())
            queue[:]=plan.get("selectors",["llm","jev"])
            auto_queue=False
        if active and queue[:1]!=[active]:
            active=None
        if not queue or not folder:
            time.sleep(.04)
            continue
        name=queue[0]
        if active is None:
            path=folder/(name+".json")
            info=json.loads(path.read_text()) if path.exists() else {}
            if "stop" not in info:
                title.text="Waiting for "+name.upper()+" results"
                time.sleep(.06)
                continue
            show(folder/(name+".usda"))
            end=ctx.get_stage().GetEndTimeCode()
            rate=ctx.get_stage().GetTimeCodesPerSecond()
            timeline.set_start_time(0)
            timeline.set_end_time((end+2400)/rate)
            timeline.set_looping(False)
            timeline.set_current_time(0)
            timeline.play()
            active=name
            advanced=False
            title.text="Skill selector: "+info.get("model",name)
            print("Playing",name,folder,flush=True)
        frame=timeline.get_current_time()*rate
        step=next((r for r in info["steps"] if r["end_frame"]>frame),None)
        if step:
            skill.text=step["action"]+(" (rejected)" if step["outcome"]!="accepted" else "")
        else:
            skill.text=info["stop"]+" | "+("retrieved" if info["retrieved"] else "not retrieved")
        if frame>10 and not advanced:
            print("Playback advancing",name,round(frame),flush=True)
            advanced=True
        if frame>=end+48:
            timeline.pause()
            queue.pop(0)
            active=None
            print("Playback complete",name,flush=True)


try:
    main()
finally:
    app.close()
