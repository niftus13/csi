---
name: pipeline-change
description: PC 수신기(pc/)의 파싱, 손실 계산, 전처리(재배열·마스크·Hampel·정규화), 특징, 판정, CSV 기록, Unity 송신, reprocess를 만들거나 고칠 때 사용한다. PC-* 요구사항과 M2·M3 작업에 적용한다.
---

# 파이프라인 변경

## 목적
PIPELINE.md 설계를 따라 수신기를 고치면서 실시간 속도(RX 3대 × 100 Hz)와 기존 형식을 지키고, 하드웨어 없이 검증한다.

## 절차
1. 요구사항 확인: PC-* ID, PIPELINE.md §4 단계 표에서 이 단계의 위치·입력·출력을 찾는다. 파라미터(창 크기, k, Hampel window 등)가 설계에 없으면 묻는다.
2. 기존 구현 조사: `pc/csi_receiver.py`의 `parse_line`, `amplitudes`, `LossCounter`, `Detector`, `run`, `selftest`와 `pc/tests/`를 읽는다. 쓸 수 있는 함수를 먼저 찾는다.
3. 설계:
   - 온라인(`run`)과 오프라인(`reprocess.py`)이 같은 함수를 쓰게 한다.
   - 형식(CSV 열, Unity JSON, CLI 옵션)이 바뀌면 받는 쪽 목록을 적는다: `tools/unity_listen.py`, `tests/test_sim_e2e.py`, README, DESIGN.md §6.2·§6.3·§6.5.
   - 패킷당 비용을 어림한다. 창 단위 계산은 0.25 s마다 한다 (PC-23).
4. 구현: 표준 라이브러리만. 깨진 입력은 버리고 센다. 주석에 PC-* ID와 PIPELINE.md 절을 단다.
5. 검증:
   - 새 함수의 정상·경계·깨진 입력 테스트를 `selftest` 또는 `pc/tests/`에 넣는다.
   - `scripts/check.sh`를 돌린다.
   - 속도에 영향이 있으면 시뮬레이터로 확인한다:
     `python3 pc/csi_receiver.py --calib 5 --log data/sim_test.csv`
     `python3 pc/tools/fake_rx.py --rx 3 --rate 100 --duration 60 --motion 20-30:0 --loss 0.02`
     lost가 주입 비율과 맞는지, RX당 Hz가 떨어지지 않았는지 본다.
6. 문서: REQUIREMENTS.md 상태·비고(날짜, "시뮬레이터 검증"인지 "실측"인지). 흐름이 바뀌면 PIPELINE.md와 Notion 데이터 흐름 페이지 ⚠️ 갱신 필요를 보고에 적는다.
7. 보고: 바뀐 처리 단계, 테스트 결과, 시뮬레이터 수치, 실측이 필요한 항목(NF-04, NF-05 등).
