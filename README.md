# Isaac Sim 시나리오 작업환경

Isaac Sim에서 **File → Open**으로 scenes 폴더의 USD 파일을 열고 뷰포트 카메라 메뉴에서 **/World/Camera**를 선택한다. 타임라인은 초당 24프레임이며 0~120프레임을 사용한다. Play를 누르거나 아래 프레임으로 이동하면 같은 카메라에서 상태를 비교할 수 있다.

| USD 파일 | 장면과 관찰 시점 |
|---|---|
| scenes/01_tabletop.usda | 선반 중간 칸 안쪽의 파란 직육면체 블록(폭 45 × 깊이 55 × 높이 180 mm, 질량 80 g)이 목표다. 앞쪽 상자는 재생 중에도 같은 위치에서 블록 일부를 가린다. 선반 왼쪽 앞 받침대에 7축 Franka Panda와 평행 그리퍼 한 세트를 설치했다. |
| scenes/02_doorway.usda | 닫힌 문 오른쪽에 우회 통로가 있다. 초록 원(0~47)은 출입 허용, 빨간 X(48~95)는 금지, 빈 표지(96~120)는 추가 확인 조건이다. |
| scenes/03_corridor.usda | 바닥 점선이 기존 경로다. 의자가 복도 옆에서 경로 중앙으로 이동하며 60프레임부터 직진 경로를 막는다. |

1번 장면은 함께 제공되는 `scenes/assets/panda.usdc`를 상대 경로로 참조한다. Stage 트리에서 가구, 표지, 카메라를 선택해 편집할 수 있다. 위치 변화는 USD 타임 샘플로 지정했다. 카메라 관측과 행동 선택을 위한 장면으로, 물체의 무게·마찰에 따른 밀기나 경로 실행 성공 여부는 측정하지 않는다. 같은 이름의 PNG에는 각 장면의 주요 관측 시점을 왼쪽부터 시간순으로 담았다.

장면 정의를 수정한 후 아래 명령을 실행하면 세 USD와 PNG를 다시 생성한다. Isaac Sim에서 직접 편집한 USD는 재생성 전에 다른 이름으로 저장한다.

```bash
cd /home/ayaori/kros
~/isaacsim/python.sh scenarios.py
```

### 선반의 손목 RGB-D 카메라

뷰포트의 카메라 목록에서 `WristDepthCamera`를 선택하면 Panda 그리퍼에 부착된 카메라 시점을 볼 수 있다. 카메라는 `panda_hand/WristSensor` 아래에 있으며 초기 자세에서는 파란 블록 방향을 향한다. 기존 `/World/Camera`는 장면 전체를 관찰한다.

```bash
~/isaacsim/python.sh scenarios.py --scene shelf --capture-existing camera_frames
```

0프레임에서 같은 시점으로 촬영한 640×480 컬러 영상과 깊이 배열은 `camera_frames/shelf/wrist/rgb.png`, `depth_m.npy`에 저장된다. 배열의 값은 카메라 영상면을 기준으로 측정한 축 방향 깊이(m)다. NumPy로 읽을 때 유한한 양수 픽셀을 사용한다.

# 기존 출입 판단 이미지 평가

시나리오 2의 단일 RGB 관측 실험이다. 초록 원은 출입 허용, 빨간 X는 출입 금지라는 실험 규약을 사용한다. 닫힌 문이 열 수 있는 상태이고 우회로가 있다는 조건을 모든 장면에서 고정한다. 빈 표지는 출입 여부를 판단할 근거가 부족한 조건이다. 실제 문 열림, 우회 가능성, 표지판 문자 이해 또는 시간에 따른 변화 감지는 평가 대상에서 제외한다.

## 영상 생성

```bash
~/isaacsim/python.sh capture.py --out door_cases --layouts 10
```

레이아웃마다 카메라 위치와 조도를 고르고, 동일 조건에서 세 표지 상태를 모두 렌더링한다. 이미지 식별자는 무작위이며 고정 시드로 재현한다. 재생성할 때에는 새 출력 디렉터리를 사용한다. labels.csv는 채점에만 사용한다.

## 비교군과 모델 실행

```bash
python3 evaluate.py door_cases --out baseline.csv
```

비교군은 화면 전체의 빨간색·초록색 픽셀 수에 따라 행동을 선택한다. 해당 색의 다른 물체가 없는 단순 장면에서는 높은 정확도를 얻을 수 있다.

Hugging Face의 facebook/sam3 모델 페이지에서 접근을 신청한다. 승인 후 터미널에서 hf auth login으로 읽기 권한 토큰을 등록한다. 프로젝트 전용 Python 환경에서 공식 Transformers 모델을 로드한다.

```bash
.venv/bin/python segment.py door_cases observations
python evaluate.py door_cases --jev my_jev:decide --observations observations --out jev.csv
```

my_jev:decide는 실제 연구 모델로 제공해야 하는 Python 함수의 예시 경로다. 함수는 이미지 크기와 객체 목록을 담은 dict를 받는다. 각 객체에는 프롬프트, 픽셀 좌표계 xyxy 경계상자, 점수, 마스크 면적, 평균 RGB, 마스크 파일명이 있다. 마스크 파일은 observations 아래에 저장한다. 함수는 open_door, detour, inspect 중 하나를 반환한다.

## 결과 해석

행은 정답, 열은 예측인 혼동행렬을 출력한다. 전체 정확도 외에 금지 조건에서 문 열기를 선택한 횟수를 해당 조건의 전체 사례 수와 함께 보고한다. 비교군과 JEV에는 같은 이미지를 사용한다. 프롬프트와 파라미터를 조정할 경우 조정에 사용한 레이아웃 전체를 최종 평가에서 제외한다. 이 실험의 독립적인 시점·조명 조합은 10개이며 각 조합의 세 이미지는 대응 표본이다.

## 대화형 선반 조작 실험

프로젝트 폴더의 Bash 터미널에서 아래와 같이 실행한다. 전체 실행은 매번 현재 선반 USD의 초기 자세에서 시작한다. 기본 실행에서는 Isaac Sim 창을 먼저 열고, 그 창에서 손목 RGB-D를 촬영한다. Qwen이 화면에서 식별한 사물 이름과 상황을 출력한 다음 사용자 입력을 기다린다. 예를 들어 `파란 블록을 집어줘`라고 입력한다.

```bash
cd ~/kros
set -a
source .env
set +a
.venv/bin/python shelf_task.py
```

Qwen이 요청 대상과 가리는 물체를 장면 목록에서 선택한다. SAM 3에는 Qwen이 나열한 모든 물체 이름을 텍스트 프롬프트로 전달한다. 분할 마스크의 깊이와 카메라 보정값을 사용해 현재 선반에서 조작 가능한 상자와 블록에 검출 결과를 대응시킨다. Jev에는 사용자 요청, 장면 설명, 검출과 깊이 요약, 상자·선반에 대한 작업환경 정보를 보내 이동 허용 여부를 묻는다. 사진과 마스크는 로컬에 저장한다.

이 실험에서 구현한 동작은 파란 블록 앞의 이동 가능한 상자를 옆으로 미는 것이다. Jev가 허용하고 대상과 장애물이 관측에서 확인되면 Panda가 상자의 탭을 옆으로 민다. 유지 판정이거나 대상·가림 관계를 확인할 수 없으면 초기 자세를 유지한다. 화면에서 앞뒤 관계를 확인하는 검사는 2D 경계상자 겹침과 마스크의 대표 깊이를 사용한다. 최종 목표물 파지는 별도의 동작이다.

실행마다 `observations/shelf_runs/` 아래에 새 폴더가 생긴다. `evidence.json`은 Jev 입력, `decision.json`은 반환된 선택과 실행 분기, `physics.log`는 상자 실제 변위다. `result.usda`를 Isaac Sim으로 열고 Play를 누르면 물리 시뮬레이션에서 기록한 관절 및 물체 움직임을 재생한다. 결과 파일은 원본 선반 USD를 참조한다. 판정 후 같은 창의 전체 카메라에서 결과가 반복 재생된다. 터미널만 사용하려면 `--no-viewer`를 붙인다. 이전 실행은 `~/isaacsim/python.sh shelf_replay.py observations/shelf_runs/<실행 폴더>/result.usda`로 재생한다.

외부 호출 없이 장면·인식까지만 확인하려면 `--prepare-only`를 붙인다. 자동 입력은 `--request '파란 블록을 집어줘'`로 지정할 수 있다. llama.cpp 실행 파일은 이 컴퓨터의 `.tools/llama-vulkan/llama-mtmd-cli`를 사용하며, 다른 위치는 `LLAMA_MTMD_CLI`로 지정한다.

## 두 번째 서랍에서 블록 꺼내기

Panda 앞 서랍장의 위에서 두 번째 칸에 블록이 있고, 서랍을 당기는 경로에 집을 수 있는 장애물이 있다. 비교기는 좌표, 서랍 개폐 상태, 그리퍼 상태를 읽는다. 카메라는 재생 화면을 보는 용도로만 쓴다.

```bash
cd ~/kros
set -a
source .env
set +a
.venv/bin/python drawer_task.py --instruction '두 번째 서랍 안에 있는 블록을 꺼내줘.'
```

기본 실행에서는 GPT-6.2-Sol이 공통 계획을 한 번 작성하고, GPT-6.2-Sol → Jev 1.14 → GPT-6-Luna 순서로 같은 초기 상태에서 스킬을 선택한다. 각 선택기는 최대 20회 선택하며 Isaac Sim 창과 보고서에 해당 모델이 표시된다. GPT 모델은 Codex CLI의 ChatGPT 로그인을, Jev는 `.env`의 `TYPESAFE_API_KEY`를 사용한다. `--selector luna`는 Luna 선택기만, `--selector both`는 기존 GPT·Jev 두 방식만 실행한다. Luna의 스킬과 동작은 `luna.json`과 `luna.usda`에 저장된다. `--model`로 공통 계획 모델과 기본 GPT 선택기를 변경할 수 있다.

새 실행은 `scenes/04_drawer_v2.usda`를 사용한다. 카메라에서 장애물을 계속 볼 수 있도록 장애물의 초기 위치와 내려놓는 위치를 분리하고, 손잡이와 서랍 안 파지점에 여유 공간을 두었다. 각 실행의 `plan.json`에 장면 이름과 당시 좌표가 기록된다. 실행 USD의 위쪽은 Z축이고 길이 단위는 미터다. 실시간 창에서는 Perspective 카메라로 둘러볼 수 있다. `Reset view`를 누르면 장애물과 서랍을 함께 보는 시점으로 돌아간다.

터미널에 인쇄된 실행 폴더의 `plan.json`은 공통 계획, `comparison.json`은 비교표 원자료다. `llm.json`과 `jev.json`에는 각 선택 직전·직후 상태와 선택 시간(초)이 있다. `llm.usda`와 `jev.usda`는 해당 시행의 동작을 재생한다.

```bash
# RUN에 터미널에 출력된 실행 폴더 경로 지정
~/isaacsim/python.sh shelf_replay.py "$RUN/llm.usda"
# 첫 창을 닫은 뒤 Jev 경로 재생
~/isaacsim/python.sh shelf_replay.py "$RUN/jev.usda"
```

성공 조건은 팔이 블록을 잡은 상태에서 서랍 밖으로 들어 올리고 `done`을 선언하는 것이다. 운동학 실행기는 Panda 관절 한계 및 IK 오차와 스킬 선행조건을 확인한다. 파지는 이상적인 고정 결합으로 모델링했으며, 접촉력·미끄러짐이나 팔 전체의 충돌은 평가하지 않는다. 스킬 선택 시간은 API 요청과 응답을 기다린 시간이며 팔 움직임은 별도로 실행한다.
