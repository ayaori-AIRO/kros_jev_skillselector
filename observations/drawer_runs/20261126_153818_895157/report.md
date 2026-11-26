# 서랍 블록 회수 실험

실행 폴더 `20261126_153818_895157`

요청문 — 두 번째 서랍 안에 있는 블록을 꺼내줘

실행 상태 — 종료

## 공통 액션 계획 · gpt-6.2-sol

공통 계획 생성 시간 — 미기록

1. 장애물을 지정된 거치 위치에 내려놓아 두 번째 서랍의 열림 경로를 확보하고 그리퍼를 비운다.
2. 두 번째 서랍을 열어 블록이 드러나게 한다.
3. 그리퍼로 블록을 단단히 잡는다.
4. 블록을 서랍장 밖의 높은 회수 지점까지 들어 올리고 그 위치에서 계속 잡고 있는다.
5. 블록을 잡아 두 번째 서랍 밖으로 들어 올린 상태에서 완료를 선언한다.

## 결과 비교

| 선택기 | 스킬 선택 횟수 | 실행 수락 | 실행 거절 | 블록 회수 | 임무 결과 | 종료 사유 | 총 판단 시간 | 평균 판단 시간 |
|---|---:|---:|---:|---|---|---|---:|---:|
| GPT | 10 | 10 | 0 | 예 | 성공 | 완료 선언 | 59.73초 | 5.97초 |
| Jev | 20 | 13 | 7 | 아니요 | 실패 | 수행 포기 | 5.69초 | 0.28초 |

스킬 선택 횟수는 선택기가 반환한 행동 수이며, 반복 선택과 종료 선언도 각각 1회로 센다. 성공은 블록을 잡아 서랍 밖으로 들어 올린 상태에서 완료를 선언한 경우다.

판단 시간은 스킬 선택을 요청한 시점부터 응답을 받을 때까지의 경과 시간이다. 반복·거절된 선택도 집계하며, 공통 계획 생성과 로봇 동작 시간은 별도로 구분한다.

## GPT 스킬 선택 순서

선택 모델 `gpt-6.2-sol`

1. `move_to(obstacle)` — 수락 · 판단 5.87초
2. `grasp()` — 수락 · 판단 6.70초
3. `move_to(parking)` — 수락 · 판단 6.40초
4. `release()` — 수락 · 판단 5.99초
5. `move_to(drawer_2)` — 수락 · 판단 6.71초
6. `open(drawer_2)` — 수락 · 판단 5.41초
7. `move_to(block)` — 수락 · 판단 5.50초
8. `grasp()` — 수락 · 판단 5.65초
9. `move_to(pickup)` — 수락 · 판단 5.25초
10. `done` — 수락 · 판단 6.25초

## Jev 스킬 선택 순서

선택 모델 `jev-latest`

1. `move_to(obstacle)` — 수락 · 판단 0.25초
2. `move_to(parking)` — 수락 · 판단 0.25초
3. `release()` — 거절 — The gripper is empty · 판단 0.26초
4. `open(drawer_2)` — 거절 — Move the empty gripper to this drawer handle first · 판단 0.29초
5. `move_to(drawer_2)` — 수락 · 판단 0.28초
6. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 0.31초
7. `move_to(obstacle)` — 수락 · 판단 0.29초
8. `move_to(parking)` — 수락 · 판단 0.24초
9. `open(drawer_2)` — 거절 — Move the empty gripper to this drawer handle first · 판단 0.26초
10. `move_to(drawer_2)` — 수락 · 판단 0.20초
11. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 0.30초
12. `move_to(obstacle)` — 수락 · 판단 0.32초
13. `move_to(parking)` — 수락 · 판단 0.41초
14. `move_to(drawer_2)` — 수락 · 판단 0.34초
15. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 0.27초
16. `move_to(obstacle)` — 수락 · 판단 0.27초
17. `move_to(parking)` — 수락 · 판단 0.31초
18. `move_to(drawer_2)` — 수락 · 판단 0.28초
19. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 0.25초
20. `give_up` — 수락 · 판단 0.31초
