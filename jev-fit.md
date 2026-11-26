# Jev fit: which tabletop papers could swap their LLM/VLM judgment for a decision model

Review date 2026-11-26. Source list: [candidates.md](candidates.md). Not yet ingested: pick papers from here for the wiki.

## Scope

- Question: in which papers could a decision model like Jev replace the judgment an LLM or generative VLM makes today, and what would that improve?
- Replaceable judgments, and only when an LLM/VLM makes them today:
  - (a) choosing the target object among candidates
  - (c) choosing the next skill from a fixed skill library
- Jev input is text/JSON state only. A VLM judgment counts only if the same decision can be made from text the existing perception already produces.
- Papers whose human interface uses speech, gestures or gaze are out.
- Out of scope: code, free-form plans, LTL/PDDL generation, continuous values (poses, waypoints, forces), part/affordance choice, success checks, perception (CLIP, GDINO, SAM).
- Grades:
  - High: the judgment is already a closed set, and a Jev strength targets a limitation the paper itself states.
  - Partial: only part of the reasoning moves to Jev, or the gain is not tied to a stated limitation.
  - None: out of scope.
- Process:
  1. Shortlist papers from the Role/Summary columns of the roughly 170 rows that use an LLM or a generative VLM. Priority order: closed-set judgment, then a stated LLM limitation (hallucination, overconfidence, asking humans, latency), then Core, then most recent.
  2. Read each shortlisted paper in full: arXiv/PMLR PDFs, the published T-RO HTML on IEEE Xplore via the Hanyang subscription, and Dream2Real also from its released code.
  3. Drop papers graded None.
  4. Second batch (2025–2026 papers only): shortlist 8, read in full, keep the 5 strongest Partials.

## Jev

Sources (checked 2026-11-26):
- [typesafe.ai](https://typesafe.ai/)
- [Introducing System One Models & Jev](https://typesafe.ai/blog/introducing-system-one-models-and-jev) (2026-09-15)
- [Jev 1.14](https://typesafe.ai/blog/jev-1-14) (2026-10-14)
- [docs.typesafe.ai](https://docs.typesafe.ai/introduction), including [Models](https://docs.typesafe.ai/models), [Confidence](https://docs.typesafe.ai/confidence) and [Model jaggedness](https://docs.typesafe.ai/model-jaggedness)

What it is:
- TypeSafe AI's first "System One model": a decision model, not a text generator.
- Input is a `state` (text or JSON; images only behind the experimental `TypeSafe-Danger-Zone-Images` flag) plus a set of typed questions.
- Every question is evaluated independently and in parallel against the same state, in one request.
- Trained with "Reinforcement Learning for Calibrated Decisions" (RLCD), against RLHF/RLVR for LLMs.

Question types:

| Type | Asks | Returns |
| --- | --- | --- |
| Choice | pick one of up to 255 predefined options | choice, probability per option, confidence |
| Score | rate on ordered, described levels | level, probabilities, confidence |
| Noul | is this statement true? | P(yes) in 0–1 |
| Box | where is it in the image? (experimental, Jev 1.14) | bbox edges, confidence |

Strengths compared with an LLM, as each one maps to these robot pipelines:

| Jev strength (vendor claim) | Robotics weakness it targets |
| --- | --- |
| Output is always one of the defined options (no type errors, no invented options) | The LLM invents objects or skills, gets arguments in the wrong order or with the wrong count, adds explanations that need filtering, or relies on fragile regex parsing |
| Calibrated probabilities and confidence on every answer | When to ask a human or confirm is set by rules or by an LLM's self-report |
| 70–500 ms per request; adding questions barely adds time | GPT-4-class calls take 1–4 s each, so interactive HRI feels slow |
| Fan-out: many independent Nouls in one call | One LLM call per object or per question |
| $0.042 per M input tokens, output free | Cost: rarely a stated problem in these papers |

Weaknesses (from the docs):
- No generation of any kind: text, code, plans or values.
- Weak at numbers, counting, comparisons and dates.
- Weak at multi-hop indirection; reads instructions literally.
- Accuracy drops when the state holds a lot of irrelevant content.
- Choice option order can bias the answer.
- Context: 64k per request, 32k per question.

## Results

10 papers, all Partial: 5 from the first batch, then 5 from the 2025–2026 batch. Papers graded None are under Screened out.

| Grade | Paper | Judgment to replace | Jev design (text state) | Expected gain | What stays LLM/code, and risks |
| --- | --- | --- | --- | --- | --- |
| Partial | [Lifelong Robot Learning with Human Assisted Language Planners](https://doi.org/10.1109/ICRA57147.2024.10610225) (ICRA 2024, Parakh et al.) | (c): GPT-4 writes Python that calls skills, and decides a skill is missing by emitting `learn_skill` | Noul screen "the listed skills can do the task", then Choice over {skills and learned variants, learn_new} with docstrings as option text. State: template scene description, task, skill docstrings | Targets stated failures: relearning the same skill under a near-duplicate name, and using `side_pick` when the scene says side reach is blocked (p.6). Table I: learn_skill correct 0.91 / correctly omitted 0.87 / re-use 0.75. Gives a calibrated "ask the human" threshold | Plan text, code, new skill name and docstring, replanning from feedback all stay GPT-4. Risks: multi-hop ("tilt mug first"), dimensions and counts in tasks, negation in the scene text |
| Partial | [Polaris](https://doi.org/10.1109/iros58592.2024.10801446) (IROS 2024, Wang et al.) | (a)+(c): GPT-4 (with the image) writes a free-text target attribute and a task; GDINO resolves the text | Choice over detected instances + Noul "the request identifies exactly one object", Choice over {pick_and_place, handover, stack, drag, locate}. State: GDINO instances with class, position, relations computed in code, dialogue | Stated problem is ambiguity; # Questions per grasp is 1.36 with GPT-4 vs 3.82 with GPT-3.5 on a text asset list (Table I). A calibrated "unique match" probability decides when to ask, and confidence could skip the per-round user confirmation | Colours and attributes come from GPT-4 reading the image, so a captioner must be added. Multi-step decomposition, dialogue text. Prompts unpublished; task list read from figures |
| Partial | [From Ambiguous Language to Verifiable Plans](https://doi.org/10.1109/tro.2026.3718074) (T-RO 2026, Zhou et al.) | (c): GPT-4o "Select skills from [A_prim] to interact with [C]" (Eq. 4). (a) candidate objects come from a free list "n most common objects that can be used if ψ" (Eq. 3), matched to the image by CLIP | Choice over A_prim per candidate + companion Noul. For (a), Noul per detected label "can `<label>` serve as <role> for ψ?", which needs a text label list the pipeline does not produce today | Drops the output filter the paper adds to remove "excessive explanatory text or unrelated items" (Sec V-C1); probabilities replace the top-n cut | The latency that matters (VLPGen 12±3 s, global replanning about 15 s) is LTLf generation, which cannot move to Jev. Execution-time substitution is decided by affordance score, not the LLM. No limitation is stated about these LLM calls |
| Partial | [Dream2Real](https://doi.org/10.1109/icra57147.2024.10611220) (ICRA 2024, Kapelyukh et al.) | (a) twice: GPT-4 picks the object to move from numbered captions (regex on free text), and marks each object Yes/No as relevant | Choice over {object_1..N} + Noul "does any object match?", Noul fan-out per object for relevance. State: instruction, aggregated captions (N ≤ 13) | Typed answers replace regex and line-count-assert parsing (from the code). The paper's one-view baseline fails on "incorrect object identification" (Sec IV-C), which confidence could flag, but no GPT-4 error count is given. Latency gain is negligible against about 6 min of rendering | Caption merge, goal and normalising captions stay GPT-4. Risks: long captions as state, depends on generated goal caption, near-identical instances (pool balls) |
| Partial | [Physically Grounded VLMs for Robotic Manipulation](https://doi.org/10.1109/icra57147.2024.10610090) (ICRA 2024, Gao et al.) | (a): GPT-4 asks PG-InstructBLIP questions in a loop, then outputs a lettered primitive plan; the real choice is which object(s), since plans are a fixed template | Choice over object letters + Noul "no object fits / impossible", Noul per object for "all X". State: OWL-ViT labels and the VLM's yes/no/unknown answers. Code can fan out the 8 fixed PhysObjects questions instead of the question loop | Removes plans with primitives "that were not provided" (App F), which the paper does not handle. Tasks like "the container you are most certain is plastic" map to probability thresholds. No latency, cost or error count reported | Free-form questions for common-knowledge tasks stay GPT-4. Superlatives ("heaviest") and AND filters belong in code. Risks: numeric comparison of confidences, large state (18 objects × 8 concepts) |
| Partial | [Double-Feedback](https://doi.org/10.1109/lra.2025.3562776) (RA-L 2025, Wang et al.) | (a)+(c): GPT-3.5/GPT-4o plan as a sequence of knowledge triplets (robot, skill, target object) from KG-structured prompts; a KG check rejects triplets whose elements are not in the KG or are out of reach, and the LLM adjusts | Code loop, per step: Choice over robot × skill (robot KG), Choice over target entity (task KG from Grounding DINO 1.5) or "done", plus companion Noul "does any feasible step exist?". State: task, KG entities with attributes, executed steps, effect-feedback text | Targets stated problems: "grounding issues" and hallucination (Sec I–II); without feedback the LLM is "prone to generating unfeasible solutions" (Sec IV-B); the KG loop can "fall into a dead loop" (Sec V). Closed choices make the existence check unnecessary, and the companion Noul escalates instead of looping | Whole-plan lookahead and replanning for tasks needing implicit background knowledge stay LLM (multi-hop). Reach check (distance) and effect decoder stay code. Evaluated mostly on ALFRED (household sim, 50 tasks); real robot is two tabletop UR5s on 2 tasks. No latency reported |
| Partial | [MultiTalk](https://doi.org/10.1109/icra55743.2025.11128486) (ICRA 2025, Devarakonda et al.) | (c-meta)+(a): GPT-4o Planner chooses among re-scan / ask the human / output a plan; a second GPT-4o (Analyzer) flags ambiguity. Target objects are referred to only by coordinates | Choice over {rescan, ask_human, plan_ready} plus Nouls "the instruction names a unique target among detected objects", "the placement is specified", "the requested object is missing"; for give-me tasks, Choice over object ids + Noul "more than one fits?". State: instruction, JSON object list (id, label, centre, size), Q/A history | Stated: the Planner alone "places the object in a random location instead of asking" (Sec IV-B.2); success 0.1/0.4 on T1/T2 without the Analyzer vs 0.8/0.9 with it (Table I). A calibrated gate could take the Analyzer's ambiguity role in one call; LLM output is "probabilistic, highly variable" (Sec IV-A). About $0.15 per plan (Sec V) | The plan itself (primitives with continuous xyz, swaps, arrangements), question text and logic critique stay GPT-4o. The ask-rate gain is inferred, not measured. Only arXiv v1 read |
| Partial | [FlowPlan](https://doi.org/10.1109/iros60139.2025.11246020) (IROS 2025, Lin et al.) | (a): GPT-4 picks the target instance from an observed list `[label, x, y, z]` using the step's spatial context. Also closed: GPT-4 repairs invalid object/action labels by "the most similar items from the valid ... list", and classifies the task type (7 types) by top-k voting | Choice over instance ids + Noul "does any instance match?", with relations (on/under/near) precomputed in code. Label repair: Choice over the object list and over the primitive list, each with a companion Noul. Task type: Choice over 7 types + Noul for slicing | Stated: replanning starts when the plan "still contains invalid items after several correction attempts" (Sec III-A); a closed Choice removes that retry loop. One call with probabilities replaces top-k voting. The "green bin" read as "trash bin" failure (Sec IV-D) could be flagged by low confidence. Context alignment itself adds little (SR 43.05 → 44.15 seen) | Language-level plan and symbolic sequence generation stay GPT-4. Risks: multi-hop relational descriptions, ALFRED object vocabulary may approach 255 (not confirmed). Main benchmark is ALFRED household; real robot is a Franka FR3. No latency reported |
| Partial | [Bridging VLM and KMP](https://doi.org/10.1109/LRA.2026.3728330) (RA-L 2026, Zhu et al.) | (a)+(c): GPT-4o extracts the skill and target from a text dialogue, then picks the unique target among GroundingDINO candidates from an annotated image, or asks again | Choice over the skill library + Noul "does any skill fit?"; Choice over candidate ids + Noul "exactly one candidate fits?" (ask when low). State: dialogue history, candidate list with attributes | Main reported failure is decision errors under target occlusion (Sec IV-A, Fig. 10); ambiguous-scene success 8/10 (Table I). A calibrated "exactly one fits" probability gives an explicit ask/act threshold | The deciding cues (colour, printed logo among near-identical mugs) are visual, so a captioner/OCR must be added before Jev can decide from text. The library holds only `pour`, so the skill Choice adds little. Read from arXiv v1; RA-L version not compared |
| Partial | [CodeDiffuser](https://doi.org/10.15607/rss.2025.xxi.072) (RSS 2025, Yin et al.) | (a): GPT-4o writes perception code; its `sel_name` call already returns one integer instance id from a tiled, labelled image of the detected instances. Pick and place instances become the attention map for the diffusion policy | Choice over pick instances and over place instances (or over pairs, ≤ 48) + Noul "does any instance match?". State: instance list (id, category, colour, ordinal position tags computed in code, book title) | Underspecified instructions are resolved by taking `detect(...)[0]` today; the Noul could flag ambiguous or unsatisfiable instructions instead. Real-world Stow Book errors are instance-selection errors (wrong title 2, wrong colour 1; Fig. 9). No LLM limitation stated beyond "bounded by VLMs and VFMs" (Sec V) | Code generation and spatial arithmetic stay LLM/code. Colour and book titles are read from pixels today, so perception must emit them as text. Risks: deliberately indirect instructions ("Sorry, the green mug", "between Urbanlike and the black book") |

## What the review shows

- **Every paper shares the same split.** An LLM still has to write something: code, plan chains, captions, LTL, questions or new skill names. Jev can take the closed choice inside that output (which skill, which object, does anything fit). The pattern that recurs:
  1. Choice over the enumerated set plus a companion Noul ("none fits"), with the probability triggering ask or confirm.
  2. Fan-out Nouls per object.
  3. Code expands templates and handles numbers and superlatives.
- **No paper states LLM latency as a limitation of the judgment Jev would take.** In the T-RO paper the large latency sits in the generative LTL step, which stays an LLM. Elsewhere latency is unreported or negligible.
- **The 2025–2026 batch ties more directly to stated LLM problems.** Double-Feedback (hallucinated triplets, dead loop), MultiTalk (Planner does not ask; a second GPT-4o is added to catch ambiguity) and FlowPlan (invalid labels, correct-and-retry, top-k voting) each built extra machinery around an unreliable closed choice. That machinery is what a Choice plus companion Noul would replace.
- **No paper reports how often the LLM's closed-set choice is wrong in real runs.** The closest are Parakh's LLM-only numbers on hand-built scenes and MultiTalk's Planner vs Planner+Analyzer success (0.1/0.4 vs 0.8/0.9). Any accuracy gain from Jev needs its own test.
- **The vendor's numbers are vendor claims:** 70–500 ms, calibration, "no hallucinations". None has been measured on robot state text.

## Skill-selection failures reported in 2025–2026 papers

Do papers where an LLM/VLM plans by picking skills or primitives report wrong picks, redundant or repeated calls, or a planner that gets stuck? 11 papers checked in full (arXiv latest versions, except Double-Feedback from the published IEEE HTML; camera-ready versions not compared).

| Paper | Wrong or infeasible pick | Redundant / repeated calls | Stuck / cycling | Countermeasure in the paper |
| --- | --- | --- | --- | --- |
| [Double-Feedback](https://doi.org/10.1109/lra.2025.3562776) (RA-L 2025) | Yes: without feedback the LLM is "prone to generating unfeasible solutions" (Sec IV-B), e.g. moving to an object out of reach, placing into a box too small | **Yes:** GPT-4o "sometimes leads to redundant actions", lowering SPL (Sec IV-A); more than GPT-3.5 | **Yes:** the KG check "may fall into a dead loop" (Sec V) | KG feasibility check before each step, effect check after the task |
| [VeriGraph](https://doi.org/10.1109/icra57385.2026.11697591) (ICRA 2026) | Yes: proposes infeasible moves (Fig. 4: plate "still has children"); "LLMs tend to forget constraints" (§III-D) | Not reported; success only checks the final scene graph | **Yes:** repeatedly proposes actions violating the same constraint, an "error cycle" (§III-D) | Scene-graph verifier with replanning; consecutive-error threshold t (accuracy 20% at t=2, 80% at t=5, 90% at t=10; Tab. IIIa) |
| [FlowPlan](https://doi.org/10.1109/iros60139.2025.11246020) (IROS 2025) | Yes: invalid action/object labels in the plan (e.g. `{pick up() → action()}`); "green bin" read as "trash bin" (Sec IV-D) | Not reported | Not reported | LLM repair to the most similar valid item, replan if invalid items remain; top-k voting for task type (Sec III-A) |
| [MALMM](https://doi.org/10.1109/iros60139.2025.11247340) (IROS 2025) | Yes: omitted function arguments, code that approaches without grasping (§IV-E). Not a fixed skill library: code over 4 low-level functions | Not discussed; the App. E log shows duplicated code blocks and 3 attempts at one call | Not reported; prompt says stop after 5 consecutive errors | Supervisor agent (+16–20 pp success, Tab. II), per-step environment feedback, code retries |
| [MultiTalk](https://doi.org/10.1109/icra55743.2025.11128486) (ICRA 2025) | Hallucination and logic errors motivate a second LLM (Analyzer); the Planner alone places objects at random instead of asking (Sec IV-B.2) | Not reported | Not reported | Analyzer LLM: success 0.1/0.4 → 0.8/0.9 on T1/T2 (Table I) |
| [Robotic Long-Horizon Manipulation with Progressive In-Context Code Generation](https://doi.org/10.1109/iros61738.2026.11777624) (DAHLIA, IROS 2026) | Mentioned only as an example ("selecting the wrong switch", Sec IV); no count | Not skill calls: wrong VLM reports cause "redundant replanning" (Sec III-D) | Not reported; loop runs until the reporter confirms completion, no stated cap | VLM reporter feedback after each episode, then replan |
| [Agentic Scene Policies](https://doi.org/10.1109/iros61738.2026.11777408) (IROS 2026) | 2 "tool misuse" of 180 queries (Fig. 6; undefined in the text). Skill choice itself: "adept at mapping query verbs to the correct skill" | Not reported | Not reported | Tools check preconditions; up to 3 retries; remapping after failed postconditions |
| [ManipGen](https://doi.org/10.1109/icra55743.2025.11128407) (ICRA 2025) | Not reported; failures are perception and control. JSON output "resolved most of the parsing/formatting issues" (App. VIII) | Not reported | Not reported | Prompt design only; plan runs open-loop |
| [Generalizable Hierarchical Skill Learning](https://doi.org/10.1109/LRA.2026.3678126) (RA-L 2026) | Not reported; failures are object segmentation (blamed on SAM2) | Not reported | Not reported | None at test time |
| [Compose by Focus](https://doi.org/10.1109/icra57385.2026.11696519) (ICRA 2026) | Not reported; "The failure is not due to the planner" (Intro) | Not reported | Not reported | None |
| [Learning Adaptive Dexterous Grasping](https://doi.org/10.1109/iros60139.2025.11246731) (AdaDexGrasp, IROS 2025) | Only where no preference is given (T1: S1 28%, S2 72%; Table III, text disagrees); hallucination with more skills is a stated concern, not an observation (Sec V) | n/a (single pick) | n/a | None |

What this shows:
- **Wrong or infeasible picks are reported by 4 papers** (Double-Feedback, VeriGraph, FlowPlan, MALMM). Each answers with added machinery: a verifier, retries, a supervisor or second LLM, voting.
- **Stuck or cycling planners are reported by 2** (Double-Feedback "dead loop", VeriGraph "error cycle"); both cap repetitions.
- **Redundant calls are stated as a problem only by Double-Feedback.** MALMM shows them in a log without comment. Re-creating the same skill under a near-duplicate name is reported only in the 2024 [Lifelong Robot Learning](https://doi.org/10.1109/ICRA57147.2024.10610225) paper.
- **No paper counts failures by type.** Closest are Agentic Scene Policies (2 of 180) and VeriGraph's threshold sweep. Most papers score only final task success, so redundant or repeated calls would not show up; absence of a report is not evidence of absence.
- **For Jev:** the added machinery exists because the closed choice is unreliable. A Choice plus companion Noul ("no feasible step") with a probability threshold targets exactly that, but no paper measures whether calibrated probabilities would replace the verifier, retry cap or second LLM.

## Screened out

- [GAS-Robo](https://doi.org/10.1109/lra.2026.3728325) (RA-L 2026): None.
  - DeepSeek-V3 outputs primitive sequences with grid coordinates and rotations (Eq. 13–14), which are continuous outputs. Its only closed LLM call labels instances task-related / small / large for voxel priority, not target selection. The paper reports full format compliance (Sec IV-F).
- [Semantic Mechanical Search](https://proceedings.mlr.press/v229/sharma23a.html) (CoRL 2023): None.
  - The LLM gives every object label an affinity score (log-probability) against the named target. A geometric planner uses those scores as weights.
  - No target or skill is chosen, so (a)/(c) do not apply.
  - It would be Partial if the scope were widened to semantic priors. The paper says it could not use GPT-4 "due to their inaccessibility to obtain affinity scores" (Sec 6), and Jev's probabilities would answer that.
- Runners-up:
  - [Language-Guided Object-Centric Diffusion Policy](https://doi.org/10.1109/icra55743.2025.11127231) (ICRA 2025): Partial, ranked 6th in the second batch. Only the policy choice among 4 trained policies is closed; targets and obstacles are free-text phrases for GroundingDINO, and no LLM limitation is stated.
  - LG-HSS (RAS 2026): skills are chosen together with numeric parameters.
  - Imagine, Verify, Execute (CoRL 2025) and AmbResVLM (IROS 2025): the decision relies on the image.
  - ThinkGrasp, FreeGrasp, ManipGen, Generalizable Hierarchical Skill Learning: the VLM chooses from the image, or the output is continuous.
