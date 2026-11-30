---
name: field-session
description: 실제 보드나 카메라로 측정·기록하는 세션(M1 첫 수신, TEST-06, M3 오탐·감지율, M4 라벨 수집, 트래커 실행)을 준비하고 결과를 정리할 때 사용한다. 사용자가 보드를 연결했거나 실측 결과를 가져왔을 때 적용한다.
---

# 실측 세션

## 목적
사람이 하드웨어 앞에서 하는 측정을 빠짐없이 준비하고, 결과를 요구사항 상태로 정확히 옮긴다. Claude는 WSL에서 보드·Windows·카메라를 직접 보지 못하므로 사용자가 실행하고 Claude는 절차·분석·기록을 맡는다.

## 절차
1. 목표 정하기: 이번 세션으로 닫을 요구사항·마일스톤과 완료 기준을 적는다 (예: TEST-06 = RX1 단독 1분 후 RX 3대 1분, RX마다 90 Hz 이상, 손실 5% 미만).
2. 사전 점검표를 사용자에게 준다:
   - 보드: `usbipd attach --wsl --busid <BUSID>`, `ls /dev/ttyUSB*`. RX id 0/1/2가 보드마다 다른지.
   - 펌웨어: `scripts/check.sh --firmware` 통과한 커밋으로 flash. 커밋 해시를 적는다.
   - PC: `CSI_AP`에 연결, IP 192.168.4.2인지, 방화벽 UDP 5005 허용.
   - 배치: HW-04 (1.5 m 정사각형, 높이 1 m, 안테나 방향). 카메라는 USB로만 (TR-07).
3. 세션 폴더: `data/<YYYY-MM-DD_HHMM>_sNN/`에 raw.csv, session.json(배치, 채널, ping Hz, 펌웨어 커밋, 메모), 필요하면 labels.csv (PIPELINE.md §5). PC-17 구현 전이면 `--log`로 CSV를 남긴다.
4. 실행 명령을 순서대로 준다 (Windows PowerShell). 빈 방 calibration 동안 사람이 공간 밖에 있어야 한다는 것을 알린다.
5. 결과 분석: 사용자가 준 출력이나 CSV로 RX별 pkts/s, lost %, bad 수, (M3) 오탐률·감지율을 계산한다. 원본 몇 줄로 buf 서브캐리어 0~1, ±27~±32 값을 확인한다 (PIPELINE.md §2.3, M1).
6. 기록: REQUIREMENTS.md 상태를 "완료" 또는 실패로 고치고 비고에 날짜·수치·세션 폴더를 쓴다. 기준 미달이면 상태를 올리지 않고 원인 후보를 적는다. MILESTONES.md 상태도 고친다.
7. 보고: 측정값, 기준 대비 통과·실패, 다음 세션에서 바꿀 것. 사용자가 실행하지 않은 단계는 확인하지 않은 것으로 적는다.
