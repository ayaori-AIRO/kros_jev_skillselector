# 서랍 블록 회수 실험

실행 폴더 `20261126_170136_551005`

요청문 — 두 번째 서랍 안에 있는 블록을 꺼내줘.

실행 상태 — 종료

## 공통 액션 계획 · gpt-6.2-sol

공통 계획 생성 시간 — 11.90초

1. 장애물을 지정된 보관 위치에 내려놓아 두 번째 서랍이 열리는 경로를 비운다.
2. 그리퍼를 비운 상태에서 위에서 두 번째 서랍을 연다.
3. 두 번째 서랍 안에 있는 블록을 잡는다.
4. 블록을 잡은 채 서랍에서 들어 올려 수납장 바깥의 높은 픽업 지점으로 옮긴다.
5. 픽업 지점에서 블록을 계속 잡고 있는 상태로 완료를 선언한다.

## 결과 비교

| 선택기 | 스킬 선택 횟수 | 실행 수락 | 실행 거절 | 블록 회수 | 임무 결과 | 종료 사유 | 총 판단 시간 | 평균 판단 시간 |
|---|---:|---:|---:|---|---|---|---:|---:|
| gpt-6.2-sol | 10 | 10 | 0 | 예 | 성공 | 완료 선언 | 67.19초 | 6.72초 |
| Jev | 20 | 14 | 6 | 아니요 | 실패 | 20회 한도 도달 | 6.93초 | 0.35초 |
| GPT-6-Luna | 11 | 10 | 1 | 예 | 성공 | 완료 선언 | 77.11초 | 7.01초 |

스킬 선택 횟수는 선택기가 반환한 행동 수이며, 반복 선택과 종료 선언도 각각 1회로 센다. 성공은 블록을 잡아 서랍 밖으로 들어 올린 상태에서 완료를 선언한 경우다.

판단 시간은 스킬 선택을 요청한 시점부터 응답을 받을 때까지의 경과 시간이다. 반복·거절된 선택도 집계하며, 공통 계획 생성과 로봇 동작 시간은 별도로 구분한다.

## gpt-6.2-sol 스킬 선택 순서

선택 모델 `gpt-6.2-sol`

1. `move_to(obstacle)` — 수락 · 판단 5.88초
2. `grasp()` — 수락 · 판단 5.84초
3. `move_to(parking)` — 수락 · 판단 6.12초
4. `release()` — 수락 · 판단 6.62초
5. `move_to(drawer_2)` — 수락 · 판단 6.84초
6. `open(drawer_2)` — 수락 · 판단 6.18초
7. `move_to(block)` — 수락 · 판단 7.13초
8. `grasp()` — 수락 · 판단 9.35초
9. `move_to(pickup)` — 수락 · 판단 6.46초
10. `done` — 수락 · 판단 6.77초

## Jev 스킬 선택 순서

선택 모델 `jev-1.14.0`

1. `move_to(obstacle)` — 수락 · 판단 0.28초
2. `move_to(parking)` — 수락 · 판단 0.28초
3. `move_to(obstacle)` — 수락 · 판단 0.32초
4. `move_to(parking)` — 수락 · 판단 0.21초
5. `open(drawer_2)` — 거절 — Move the empty gripper to this drawer handle first · 판단 0.21초
6. `move_to(drawer_2)` — 수락 · 판단 0.30초
7. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 0.25초
8. `move_to(obstacle)` — 수락 · 판단 0.25초
9. `move_to(parking)` — 수락 · 판단 0.25초
10. `open(drawer_2)` — 거절 — Move the empty gripper to this drawer handle first · 판단 0.21초
11. `move_to(drawer_2)` — 수락 · 판단 0.24초
12. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 1.73초
13. `move_to(obstacle)` — 수락 · 판단 0.30초
14. `move_to(parking)` — 수락 · 판단 0.35초
15. `move_to(obstacle)` — 수락 · 판단 0.25초
16. `move_to(parking)` — 수락 · 판단 0.29초
17. `open(drawer_2)` — 거절 — Move the empty gripper to this drawer handle first · 판단 0.42초
18. `move_to(drawer_2)` — 수락 · 판단 0.26초
19. `open(drawer_2)` — 거절 — Obstacle intersects this drawer's swept volume · 판단 0.25초
20. `move_to(obstacle)` — 수락 · 판단 0.29초

## GPT-6-Luna 스킬 선택 순서

선택 모델 `gpt-6-luna`

1. `move_to(obstacle)` — 수락 · 판단 7.96초
2. `grasp()` — 수락 · 판단 6.44초
3. `move_to(parking)` — 수락 · 판단 5.80초
4. `release()` — 수락 · 판단 7.24초
5. `open(drawer_2)` — 거절 — Move the empty gripper to this drawer handle first · 판단 6.34초
6. `move_to(drawer_2)` — 수락 · 판단 5.48초
7. `open(drawer_2)` — 수락 · 판단 7.40초
8. `move_to(block)` — 수락 · 판단 6.71초
9. `grasp()` — 수락 · 판단 6.49초
10. `move_to(pickup)` — 수락 · 판단 9.74초
11. `done` — 수락 · 판단 7.50초
