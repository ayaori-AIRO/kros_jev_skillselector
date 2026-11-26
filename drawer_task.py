"""Run a paired known-state drawer skill selection trial in an Isaac USD scene."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import shutil
import subprocess
import tempfile
import time

import requests

from drawer_report import save_report
from drawer_world import SCENE_NAME, ACTIONS, SKILLS
from shelf_jev import ask_choice

ROOT = Path(__file__).resolve().parent
MODEL = "gpt-6.2-sol"
LUNA_MODEL = "gpt-6-luna"
JEV_MODEL = "jev-1.14.0"
CODEX_MODELS = {MODEL, LUNA_MODEL}
RULES = ("Drawers are numbered from the top. Positions are known world coordinates in metres. "
         "A swept-volume obstruction must be cleared before opening a drawer. Parking is a supported "
         "placement site. Pickup is a raised waypoint outside the cabinet. Success means the block "
         "is held and lifted outside drawer_2. After success declare completion.")
SELECT = ("Select exactly one next executable skill to advance the user's instruction using the plan, "
          "current state, previous outcomes and skill descriptions. Use give_up only if impossible.")
OPTIONS = {s.replace("(", "_").replace(")", "").rstrip("_"): s for s in ACTIONS}
CRITERIA = {k: v + " — " + SKILLS[v.split("(")[0]] for k, v in OPTIONS.items()}


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(path)


def generate(model, instruction, state, schema):
    if model in CODEX_MODELS:
        extensions = sorted(Path.home().glob(".vscode/extensions/openai.chatgpt-*/bin/linux-x86_64/codex"))
        binary = os.getenv("CODEX_BIN") or (str(extensions[-1]) if extensions else shutil.which("codex"))
        if not binary:
            raise ValueError(f"Codex CLI is required for {model}")
        with tempfile.TemporaryDirectory(prefix="drawer-decision-") as tmp:
            directory = Path(tmp)
            schema_file = directory/"schema.json"
            answer = directory/"answer.json"
            schema_file.write_text(json.dumps(schema))
            env = {k:v for k,v in os.environ.items() if k not in
                   ("OPENAI_API_KEY","CODEX_API_KEY","TYPESAFE_API_KEY","LD_PRELOAD","LD_LIBRARY_PATH")}
            prompt = instruction+" Use only the supplied state. Do not use tools.\n"+json.dumps(state,ensure_ascii=False)
            try:
                proc = subprocess.run([binary,"exec","--ephemeral","--ignore-user-config",
                    "--skip-git-repo-check","-s","read-only","-m",model,"--output-schema",
                    str(schema_file),"-o",str(answer),"-"],cwd=directory,input=prompt,text=True,
                    capture_output=True,env=env,timeout=150)
            except (OSError,subprocess.TimeoutExpired) as exc:
                raise ValueError("Codex CLI could not finish the decision") from exc
            if proc.returncode or not answer.is_file():
                errors = [line for line in proc.stderr.splitlines() if line.startswith("ERROR:")]
                raise ValueError(errors[-1][:400] if errors else "Codex CLI returned no decision")
            return json.loads(answer.read_text())
    response = requests.post("https://api.openai.com/v1/chat/completions", timeout=90,
        allow_redirects=False, headers={"Authorization":"Bearer "+os.environ["OPENAI_API_KEY"]},
        json={"model":model,"store":False,
              "messages":[{"role":"system","content":instruction},
                          {"role":"user","content":json.dumps(state,ensure_ascii=False)}],
              "temperature":0,"response_format":{"type":"json_schema","json_schema":{
                  "name":"decision","strict":True,"schema":schema}}})
    if response.status_code == 429:
        try:
            error = response.json().get("error", {})
        except ValueError:
            error = {}
        kind = error.get("code") or error.get("type") or "unknown"
        raise requests.HTTPError(f"OpenAI HTTP 429 ({kind})", response=response)
    response.raise_for_status()
    message = response.json()["choices"][0]["message"]
    if not message.get("content"):
        raise ValueError(message.get("refusal") or "GPT returned an empty decision")
    return json.loads(message["content"])


def schema(name, field):
    return {"type":"object","properties":{name:field},"required":[name],"additionalProperties":False}


def trial(folder, selector, model, common, live, checkpoint):
    from drawer_motion import Executor
    sim = Executor(folder/(selector+".usda"), live.open_stage)
    label = model
    history = []
    if sim.world.observe()!=common["initial"]:
        raise RuntimeError("Paired trial initial state mismatch")
    report = {"selector":selector,"model":model,
              "plan_hash":common["plan_hash"],"steps":history}
    stop = "step_limit"
    for _ in range(20):
        payload = {**common,"current_state":sim.world.observe(),"history":[
            [r["action"],r["outcome"]] for r in history]}
        live.status(label, f"Step {len(history)+1} | Selecting skill...")
        start = time.monotonic()
        try:
            if selector=="jev":
                key = live.call(ask_choice, payload, SELECT, CRITERIA, model)
            else:
                key = live.call(generate, model, SELECT, {**payload,"choices":CRITERIA},
                               schema("action",{"type":"string","enum":list(OPTIONS)}))["action"]
            action = OPTIONS[key]
        except (requests.RequestException, KeyError, ValueError) as exc:
            stop = "selector_error"
            report["error"] = str(exc)
            report["failed_call_seconds"] = time.monotonic()-start
            break
        elapsed = time.monotonic()-start
        report["pending_action"] = action
        report["pending_selection_seconds"] = elapsed
        write(folder/(selector+".json"), report)
        checkpoint()
        start_frame = sim.frame
        outcome = "accepted"
        try:
            live.status(label, f"Step {len(history)+1} | {action}")
            sim.apply(action, live.motion)
        except ValueError as exc:
            outcome = str(exc)
        # Hold each decision on screen so rejected and terminal choices are visible too.
        sim.frame += 24
        sim.record(sim.q,sim.world.items,sim.world.drawers,sim.jaw)
        live.status(label, f"{action} | {outcome}")
        live.motion(sim.frame-24,sim.frame)
        history.append(dict(action=action,outcome=outcome,selection_seconds=elapsed,
                            before=payload["current_state"],after=sim.world.observe(),
                            start_frame=start_frame,end_frame=sim.frame))
        del report["pending_action"], report["pending_selection_seconds"]
        print(selector, len(history), action, outcome, flush=True)
        write(folder/(selector+".json"), report)
        checkpoint()
        if sim.world.finished:
            stop = action
            break
    sim.save()
    goal = sim.verified_goal()
    report.update(stop=stop, retrieved=goal, success=goal and stop=="done", decisions=len(history),
                  rejected=sum(r["outcome"]!="accepted" for r in history),
                  selection_seconds=sum(r["selection_seconds"] for r in history))
    report["mean_selection_seconds"] = (report["selection_seconds"]/len(history) if history else None)
    write(folder/(selector+".json"),report)
    return {k:v for k,v in report.items() if k!="steps"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instruction", default="두 번째 서랍 안에 있는 블록을 꺼내줘.")
    parser.add_argument("--selector", choices=["all","both","gpt","llm","luna","jev"], default="all")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", MODEL))
    args = parser.parse_args()
    if args.model not in CODEX_MODELS and not os.getenv("OPENAI_API_KEY"):
        parser.error("Set OPENAI_API_KEY in ~/kros/.env and load it with: set -a; source .env; set +a")
    if args.selector in ("all","both","jev") and not os.getenv("TYPESAFE_API_KEY"):
        parser.error("Load TYPESAFE_API_KEY from .env first")
    # Launch Kit's bundled Python before importing its USD bindings.
    if not os.environ.get("KROS_DRAWER_KIT"):
        launcher = Path.home()/"isaacsim/python.sh"
        os.execve(str(launcher),[str(launcher),str(Path(__file__).resolve()),*sys.argv[1:]],
                  {**os.environ,"KROS_DRAWER_KIT":"1"})
    from drawer_live import Live
    live = Live()
    try:
        run(args, live)
    except InterruptedError:
        print("Live experiment stopped.")
    except Exception as exc:
        live.status("Experiment stopped",str(exc))
        print(str(exc), file=sys.stderr, flush=True)
        raise
    else:
        while live.app.is_running():
            live.app.update()
    finally:
        live.close()


def run(args, live):
    folder = ROOT/"observations/drawer_runs"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    folder.mkdir(parents=True)
    print(folder,flush=True)
    groups = {"all":["llm","jev","luna"], "both":["llm","jev"], "gpt":["llm"]}
    order = groups.get(args.selector, [args.selector])
    def checkpoint(status="진행 중"):
        save_report(folder, args.instruction, args.model, order, status)

    checkpoint()
    print(f"결과 보고서: {folder/'report.md'}", flush=True)
    try:
        run_experiment(args, live, folder, order, checkpoint)
    except (InterruptedError, KeyboardInterrupt):
        checkpoint("사용자 중단")
        raise
    except Exception as exc:
        checkpoint(f"실행 오류 — {exc}")
        raise
    checkpoint("종료")


def run_experiment(args, live, folder, order, checkpoint):
    from drawer_motion import Executor
    initial = Executor(folder/"initial.usda",live.open_stage)
    initial.save()
    live.status("GPT planner","Generating shared plan...")
    common = dict(instruction=args.instruction,rules=RULES,skills=SKILLS,initial=initial.world.observe())
    milestone = {"type":"object","properties":{k:{"type":"string"} for k in ("en","ko")},
                 "required":["en","ko"],"additionalProperties":False}
    start = time.monotonic()
    try:
        plan = live.call(generate,args.model,"Plan ordered high-level milestones for the user's instruction. "
                        "Write each milestone in English (en) with a faithful Korean translation (ko). Keep the final state consistent with the success "
                        "condition. Leave skill selection to the controller.",common,
                        schema("milestones",{"type":"array","items":milestone}))
        planning_seconds = time.monotonic()-start
    except (requests.RequestException,ValueError,KeyError) as exc:
        write(folder/"comparison.json",{"status":"planner_error","planner":args.model,
                                       "error":str(exc),"completed_trials":0})
        raise
    if not plan.get("milestones"):
        raise ValueError("GPT returned an empty plan")
    common["plan"] = [step["en"] for step in plan["milestones"]]
    common["plan_hash"] = hashlib.sha256(json.dumps(common["plan"]).encode()).hexdigest()
    write(folder/"plan.json",{"selectors":order,"plan_ko":[step["ko"] for step in plan["milestones"]],
                              "planning_seconds":planning_seconds,"scene":SCENE_NAME,"planner":args.model,"backend":"codex_cli" if args.model in CODEX_MODELS else "openai_api",**common})
    checkpoint()
    results = {}
    selection_models = {"llm":args.model,"jev":JEV_MODEL,"luna":LUNA_MODEL}
    for selector in order:
        result = trial(folder,selector,selection_models[selector],common,live,checkpoint)
        results[selector] = result
        write(folder/"comparison.json",results)
        checkpoint()
        live.status(selection_models[selector], result.get("error",result["stop"]))
        live.wait(2)


if __name__=="__main__":
    main()
