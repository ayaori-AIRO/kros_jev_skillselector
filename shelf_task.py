"""Interactive Qwen -> SAM 3 -> Jev -> simulated Panda shelf task."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import signal
import time

import numpy as np
from PIL import Image
from shelf_jev import ask_choice

ROOT = Path(__file__).resolve().parent
ISAAC = Path(os.environ.get("ISAAC_PYTHON", Path.home() / "isaacsim/python.sh"))
MODELS = ROOT / "models/qwen3-vl-4b"


def qwen(image, prompt, schema):
    executable = os.getenv("LLAMA_MTMD_CLI") or shutil.which("llama-mtmd-cli") or str(ROOT/".tools/llama-vulkan/llama-mtmd-cli")
    result = subprocess.run([
        executable, "-m", str(MODELS/"Qwen3VL-4B-Instruct-Q4_K_M.gguf"),
        "--mmproj", str(MODELS/"mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf"),
        "--image", str(image), "-p", prompt, "--json-schema", json.dumps(schema),
        "-ngl", "99", "-c", "4096", "-n", "650", "--temp", "0",
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise RuntimeError(f"Qwen 실행 실패: {result.stderr[-1500:]}")
    return json.loads(result.stdout.strip())


def fields(**properties):
    return {"type":"object", "properties":properties, "required":list(properties),
            "additionalProperties":False}


def grounded_instances(masks, wrist):
    obs = json.loads((masks/"rgb.json").read_text())
    cal = json.loads((wrist/"camera.json").read_text())
    depth = np.load(wrist/"depth_m.npy")
    height,width = depth.shape
    result = []
    for obj in obs["objects"]:
        mask = np.asarray(Image.open(masks/obj["mask_file"]),dtype=bool)
        y,x = np.nonzero(mask & np.isfinite(depth) & (depth>0))
        if not len(x):
            continue
        z = depth[y,x]
        points = np.stack(((x+.5-width/2)*z/cal["fx"], -(y+.5-height/2)*z/cal["fy"],
                           -z, np.ones_like(z)), axis=1)
        world = points @ np.asarray(cal["camera_to_world"]).T
        # Associate observed surfaces with the known shelf fixture for execution.
        # These volumes are never supplied to SAM or used to label its masks.
        registration = None
        for name,lo,hi in [
            ("box",[-.30,-.285,.933],[.11,-.032,1.208]),
            ("block",[.079,.119,.933],[.132,.181,1.119]),
        ]:
            inside = np.all((world[:,:3] >= lo) & (world[:,:3] <= hi),axis=1)
            if inside.mean() > .75:
                registration = name
        result.append(dict(label=obj["prompt"],score=obj["score"],box=obj["box_xyxy"],
                           depth_m=float(np.median(z)),fixture=registration))
    return result


def candidate_in_front(target, obstacle):
    a,b = target["box"],obstacle["box"]
    return (obstacle["depth_m"] < target["depth_m"] and min(a[2],b[2])>max(a[0],b[0])
            and min(a[3],b[3])>max(a[1],b[1]))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", help="Use a supplied instruction instead of prompting")
    parser.add_argument("--prepare-only", action="store_true", help="Save evidence locally before the Jev request")
    parser.add_argument("--no-viewer", action="store_true", help="Save the replay without opening the Isaac Sim window")
    args = parser.parse_args()
    out = ROOT/"observations"/"shelf_runs"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    out.mkdir(parents=True)
    gui = not args.prepare_only and not args.no_viewer
    if gui and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        raise SystemExit("그래픽 세션을 찾을 수 없습니다. 데스크톱 터미널에서 실행하거나 --no-viewer를 사용하세요.")
    viewer = None
    try:
        if gui:
            print("Isaac Sim 창을 여는 중입니다…", flush=True)
            with (out/"physics.log").open("w") as log:
                viewer = subprocess.Popen([ISAAC, ROOT/"shelf_motion.py", "interactive", out/"result.usda"],
                                          stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            while not (out/"viewer.ready").exists():
                if viewer.poll() is not None:
                    raise RuntimeError(f"Isaac Sim 시작 실패: {out/'physics.log'}")
                time.sleep(.2)
            print("Isaac Sim 선반 장면이 열렸습니다. 터미널에서 작업을 계속하세요.", flush=True)
        perform_task(args, out, viewer)
    finally:
        if viewer is not None and viewer.poll() is None:
            os.killpg(viewer.pid, signal.SIGTERM)
            viewer.wait()


def perform_task(args, out, viewer):
    wrist = out/"shelf/wrist"
    if viewer is None:
        cached = ROOT/"camera_frames/shelf/wrist"
        source_time = max(p.stat().st_mtime for p in (ROOT/"scenes/01_tabletop.usda",ROOT/"scenes/assets/panda.usdc"))
        required = [cached/name for name in ("rgb.png","depth_m.npy","camera.json")]
        if all(p.is_file() and p.stat().st_mtime >= source_time for p in required):
            wrist.mkdir(parents=True)
            for p in required:
                shutil.copy2(p,wrist/p.name)
        else:
            print("Isaac Sim 손목 카메라 촬영 중…", flush=True)
            with (out/"capture.log").open("w") as log:
                subprocess.run([ISAAC, ROOT/"scenarios.py","--scene","shelf","--capture-existing",out],
                               check=True, stdout=log,stderr=subprocess.STDOUT)
    text = {"type":"string"}
    inventory = qwen(wrist/"rgb.png",
        "Describe every distinct visible object and its visible condition, including occlusions. "
        "Give each object a short concrete English segmentation prompt (color plus noun) "
        "in label, and a Korean description in situation. Do not invent hidden objects. Return JSON.",
        fields(objects={"type":"array","minItems":1,"maxItems":15,"items":fields(label=text,situation=text)}))
    print("\n손목 카메라에서 식별한 사물과 상황", flush=True)
    objects = inventory["objects"]
    for item in objects:
        print(f"- {item['label']}: {item['situation']}", flush=True)
    labels = list(dict.fromkeys(item["label"].strip() for item in objects if item["label"].strip()))
    request = args.request or input("무엇을 집을까요? ").strip()
    if not labels:
        raise ValueError("VLM이 보이는 물체 이름을 식별하지 못했습니다.")
    if not request:
        raise ValueError("목표물 요청이 비어 있습니다.")
    intent = qwen(wrist/"rgb.png",
        f"User instruction: {request}\nObserved labels: {json.dumps(labels)}. Select the requested "
        "target and the object visibly occluding it. Use none for absent, ambiguous or unclear. Return JSON.",
        fields(target={"enum":[*labels,"none"]},obstacle={"enum":[*labels,"none"]}))
    masks = out/"masks"
    subprocess.run([sys.executable, ROOT/"segment.py",wrist,masks,"--scene","shelf","--prompts",*labels],
                   check=True, env={**os.environ,"HF_HUB_OFFLINE":"1"})
    detected = grounded_instances(masks,wrist)
    for obj in detected:
        print(f"SAM 3: {obj['label']} | 점수 {obj['score']:.3f} | 중앙 깊이 {obj['depth_m']:.2f} m",flush=True)
    targets = [o for o in detected if o["label"]==intent["target"] and o["fixture"]=="block"]
    obstacles = [o for o in detected if o["label"]==intent["obstacle"] and o["fixture"]=="box"]
    evidence = any(candidate_in_front(t,b) for t in targets for b in obstacles)
    state = dict(request=request,inventory=objects,selection=intent,detections=detected,
                 foreground_occluder_confirmed=evidence,
                 fixture_context="The registered cardboard box is loose training equipment with a gripping tab. Shelf parts are fixed. Unknown items have no movement permission.")
    (out/"evidence.json").write_text(json.dumps(state,ensure_ascii=False,indent=2))
    if args.prepare_only:
        print("로컬 관측 저장:",out/"evidence.json")
        return
    execute(state, out, viewer)


def execute(state, out, viewer=None):
    answer = ask_choice(state,
        "May the Panda relocate the selected occluder to access the user's target? Consider whether it blocks the target and is movable and permitted. Hold if uncertain, fixed, fragile or no relocation is necessary.",
        {"move":"Relocation is warranted and permitted.", "hold":"Leave the obstacle in place."})
    action = "move" if state["foreground_occluder_confirmed"] and answer=="move" else "hold"
    report = dict(state=state,jev=answer,simulation_action=action)
    (out/"decision.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(f"요청: {state['request']} / 목표와 가림 물체: {state['selection']} / Jev: {answer} / 실행: {action}",flush=True)
    if viewer is not None:
        command = out/"motion.tmp"
        command.write_text(action)
        command.replace(out/"motion.command")
        print("같은 Isaac Sim 창에서 동작을 계산하고 재생합니다. 종료하려면 창을 닫으세요.", flush=True)
        while "MOTION_OK" not in (out/"physics.log").read_text(errors="replace"):
            if viewer.poll() is not None:
                raise RuntimeError(f"Isaac Sim 동작이 중단되었습니다: {out/'physics.log'}")
            time.sleep(.3)
    else:
        with (out/"physics.log").open("w") as log:
            subprocess.run([ISAAC, ROOT/"shelf_motion.py",action,out/"result.usda"],check=True,
                           stdout=log,stderr=subprocess.STDOUT)
    if "MOTION_OK" not in (out/"physics.log").read_text():
        raise RuntimeError(f"시뮬레이션 확인 실패: {out/'physics.log'}")
    displacement = next(line for line in (out/"physics.log").read_text().splitlines()
                        if line.startswith("Box displacement"))
    print(displacement)
    print("재생할 Isaac Sim 파일:",out/"result.usda",flush=True)
    if viewer is not None:
        viewer.wait()


if __name__ == "__main__":
    run()
