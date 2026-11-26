"""Summarize the recorded plan and skill choices for a single drawer experiment."""
import json

LABELS = {"llm": "GPT", "jev": "Jev", "luna": "GPT-6-Luna"}
STOPS = {"done": "완료 선언", "give_up": "수행 포기", "step_limit": "20회 한도 도달",
         "selector_error": "선택기 오류"}


def read(folder, name):
    path = folder / (name + ".json")
    return json.loads(path.read_text()) if path.exists() else {}


def seconds(value):
    return "미기록" if value is None else f"{value:.2f}초"


def save_report(folder, instruction, model, order, status):
    plan = read(folder, "plan")
    lines = ["# 서랍 블록 회수 실험", "", f"실행 폴더 `{folder.name}`", "",
             f"요청문 — {instruction}", "", f"실행 상태 — {status}", "",
             f"## 공통 액션 계획 · {model}", ""]
    if plan:
        lines.extend([f"공통 계획 생성 시간 — {seconds(plan.get('planning_seconds'))}", ""])
    lines.extend(f"{i}. {step}" for i, step in enumerate(plan.get("plan_ko", plan.get("plan", [])), 1))
    if not plan.get("plan"):
        lines.append("저장된 계획 없음")
    lines.extend(["", "## 결과 비교", "",
                  "| 선택기 | 스킬 선택 횟수 | 실행 수락 | 실행 거절 | 블록 회수 | 임무 결과 | 종료 사유 | 총 판단 시간 | 평균 판단 시간 |",
                  "|---|---:|---:|---:|---|---|---|---:|---:|"])
    details = []
    for selector in order:
        trial = read(folder, selector)
        name = model if selector == "llm" else LABELS[selector]
        steps = trial.get("steps", [])
        pending = trial.get("pending_action")
        accepted = sum(s["outcome"] == "accepted" for s in steps)
        stop = trial.get("stop")
        retrieved = {True:"예", False:"아니요"}.get(trial.get("retrieved"), "미확정")
        result = {True:"성공", False:"실패"}.get(trial.get("success"), "미확정")
        if stop == "selector_error":
            result = "오류"
        timings = [step.get("selection_seconds") for step in steps]
        if pending:
            timings.append(trial.get("pending_selection_seconds"))
        total = sum(timings) if timings and None not in timings else None
        mean = total / len(timings) if total is not None else None
        lines.append(f"| {name} | {len(steps)+int(bool(pending))} | {accepted} | {len(steps)-accepted} | "
                     f"{retrieved} | {result} | {STOPS.get(stop, '—')} | {seconds(total)} | {seconds(mean)} |")
        details.extend(["", f"## {name} 스킬 선택 순서", ""])
        if trial.get("model"):
            details.extend([f"선택 모델 `{trial['model']}`", ""])
        for i, step in enumerate(steps, 1):
            outcome = step["outcome"]
            outcome = "수락" if outcome == "accepted" else f"거절 — {outcome}"
            details.append(f"{i}. `{step['action']}` — {outcome} · 판단 {seconds(step.get('selection_seconds'))}")
        if pending:
            details.append(f"{len(steps)+1}. `{pending}` — 실행 결과 미확정 · 판단 {seconds(trial.get('pending_selection_seconds'))}")
        if not steps and not pending:
            details.append("기록된 스킬 선택 없음")
        if trial.get("error"):
            details.extend(["", f"선택기 오류 — {trial['error']} (실패한 요청 대기 시간 {seconds(trial.get('failed_call_seconds'))})"])
    lines.extend(["", "스킬 선택 횟수는 선택기가 반환한 행동 수이며, 반복 선택과 종료 선언도 각각 1회로 센다. "
                  "성공은 블록을 잡아 서랍 밖으로 들어 올린 상태에서 완료를 선언한 경우다.", "", "판단 시간은 스킬 선택을 요청한 시점부터 응답을 받을 때까지의 경과 시간이다. "
                  "반복·거절된 선택도 집계하며, 공통 계획 생성과 로봇 동작 시간은 별도로 구분한다.", *details])
    path = folder / "report.md"
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text("\n".join(lines)+"\n", encoding="utf-8")
    tmp.replace(path)
