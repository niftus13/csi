# 개발 마일스톤

마일스톤(M0~M8)은 세부 단계(M1.2 같은 번호)로 나눕니다. 세부 단계에 적힌 완료 기준을 모두 만족해야 그 마일스톤이 끝납니다.
Notion "개발 마일스톤"과 같은 내용입니다 (2026-11-30 동기화). 둘이 다르면 이 파일이 기준입니다.

## 진행 규칙

- 마일스톤은 순서대로 끝냅니다. 앞 마일스톤이 끝나기 전에 시작할 수 있는 예외는 아래 두 가지입니다 (2026-11-30 결정).
  - 실기기가 필요 없는 WSL 작업(표시: `WSL`)은 앞 마일스톤의 실기기 단계를 기다리지 않고 진행할 수 있습니다. 하지만 마일스톤 완료로 처리하려면 그 마일스톤의 실기기 단계까지 끝나야 합니다.
  - M7(카메라 트래커)은 보드·CSI와 상관이 없어 다른 마일스톤과 병렬로 진행합니다. M8은 M6과 M7이 모두 끝난 뒤에 시작합니다.
- 검증 표시: `WSL` = `scripts/check.sh` 또는 시뮬레이터로 확인합니다. `실기기` = 보드로 측정합니다(`field-session` Skill). `Windows` = Windows Python·카메라·Unity에서 사람이 확인합니다.
- 시뮬레이터나 WSL로만 확인한 단계는 "구현"으로 둡니다. 실기기·Windows 확인까지 끝나야 "완료"입니다.
- 세부 단계가 끝나면 이 파일의 상태와 docs/REQUIREMENTS.md의 상태·비고(날짜, 검증 방법)를 같은 변경에서 고칩니다.

## 요약

| 마일스톤 | 단계 | 내용 | 세부 단계 | 상태 |
| --- | --- | --- | --- | --- |
| M0 | P0 | 개발 환경 준비 | M0.1~M0.4 | 진행 중 (M0.1 완료, 보드 연결 대기) |
| M1 | P0 | 첫 CSI 수신 | M1.1~M1.4 | 대기 |
| M2 | P0 | 수신기 구조 정리, 원본 기록 | M2.1~M2.4 | 대기 |
| M3 | P1 | 전처리, 감지 개선 | M3.1~M3.6 | 대기 |
| M4 | P2 | 라벨 데이터 수집 | M4.1~M4.4 | 대기 |
| M5 | P3 | 동작 분류, 영역 추정 | M5.0~M5.5 | 대기 |
| M6 | P4 | Unity 표시 | M6.1~M6.4 | 대기 |
| M7 | P5 | 카메라 트래커 (병렬) | M7.1~M7.4 | 진행 중 (M7.1 구현) |
| M8 | P5 | 카메라 + Wi-Fi 결합 | M8.1~M8.4 | 대기 |

## 2026-11-30 결정

하네스 점검에서 나온 질의를 아래 추천안으로 정했습니다. 바꾸려면 이 표와 해당 세부 단계를 함께 고칩니다.

| # | 질의 | 결정 | 반영 |
| --- | --- | --- | --- |
| 1 | Stop 훅에서 펌웨어 빌드 | 넣지 않습니다. 빌드가 훅 timeout(120 s)을 넘을 수 있습니다. 펌웨어를 바꾸면 `firmware-change` Skill대로 `scripts/check.sh --firmware`를 직접 돌립니다 | 하네스 변경 없음 |
| 2 | 실측 결과 분석 | 스크립트로 만듭니다: `pc/tools/session_report.py` (표준 라이브러리, `parse_line` 재사용) | M1.1, M2.3 |
| 3 | Windows 세션 데이터 위치 | Windows에서 WSL 저장소를 직접 열고 실행합니다 (`\\wsl.localhost\<배포판>\home\ubuntu\workspace\csi`). 그러면 데이터가 저장소의 `data/`(커밋 제외)에 바로 쌓여 복사가 필요 없습니다. 기록량은 RX 3대 기준 시간당 약 600 MB(초당 약 170 KB)라 9P 경로로도 충분할 것으로 봅니다 | M0.4에서 확인 |
| 4 | 마일스톤 완료 점검 | 새 Skill은 만들지 않습니다. 이 파일의 세부 단계별 완료 기준으로 점검하고, `csi-reviewer`에 상태 대조 항목을 둡니다 | `.claude/agents/csi-reviewer.md` |
| 5 | M2 모듈 분리 후 진입점 | `pc/csi_receiver.py`를 CLI 진입점으로 남깁니다. 함수·경로가 바뀌면 같은 변경에서 CLAUDE.md, Skill, reviewer, `scripts/check.sh`를 고칩니다 | M2.1 |
| 6 | M3에서 NF-05 정답 구간 | 시각표 방식입니다. 정해진 순서(빈 방 → 움직임)로 측정하고 구간 시각을 session.json에 적어 정답으로 씁니다. 라벨 도구는 M4에서 만듭니다 | M3.6, NF-05 비고 |
| 7 | M3 파라미터 | PIPELINE.md §4 값을 그대로 씁니다: Hampel window 7·5 MAD, 1 s 창·0.25 s 간격, MOTION 4회·IDLE 3회 연속, calibration 10 s. k는 지금 기본값 3.0에서 시작합니다. 조정은 reprocess.py로 비교한 뒤에 합니다 | M3.2, M3.4, M3.6 |
| 8 | 수신기 numpy | M5를 시작할 때 정합니다. 그 전까지 `pc/`는 표준 라이브러리만 씁니다 | M5.0, DESIGN.md §8 |
| 9 | 분류 평가 누수 | 테스트로 막습니다. 학습과 평가에 같은 세션 id가 들어가면 실패하는 단언을 둡니다 | M5.2 |
| 10 | Unity | 프로젝트는 `unity/` 안에 둡니다. 버전은 Unity 6 LTS를 추천하고, M6.1에서 설치된 버전을 `ProjectVersion.txt`로 고정합니다. 검증은 WSL의 JSON 계약 테스트(`unity_listen.py`)와 Windows 수동 확인을 함께 씁니다. M6.1에서 `unity/CLAUDE.md`를 추가합니다 | M6.1 |
| 11 | 트래커 결합 위치 | 수신기가 UDP 5006을 같은 루프에서 select로 읽습니다 (PIPELINE.md §3.3, 로컬 UDP). 결합 메시지 형식은 M8.1에서 DESIGN.md §6에 정합니다. M7은 병렬로 진행할 수 있습니다 | M8.1, 진행 규칙 |

## M0 개발 환경 준비

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M0.1 | 툴체인 고정, TX/RX 빌드 | ESP-IDF v5.5.6, `scripts/check.sh --firmware` 통과, main.c 경고 없음 | WSL | NF-08, TEST-05 | 완료 (2026-11-29) |
| M0.2 | 보드 인식 | 4대 모두 USB-UART 칩(CH340/CP2102) 확인, 드라이버 설치, `usbipd attach` 후 `/dev/ttyUSB*`가 보임. 데이터 케이블·전원 4구 확보 | 실기기 | HW-01, HW-02 | 대기 |
| M0.3 | 플래싱 | TX 1대, RX 3대(RX id 0/1/2) flash. monitor에서 TX AP 시작, RX의 AP 연결·ping 시작 로그 확인. 보드별 역할·id·펌웨어 커밋 해시를 기록 | 실기기 | FW-CFG-01, FW-CFG-02 | 대기 |
| M0.4 | Windows 실행 환경 | Windows Python 버전 기록. WSL 저장소 경로(결정 3)에서 `python pc\csi_receiver.py --selftest` 통과. CSI_AP 연결 후 IP 192.168.4.2. 방화벽 UDP 5005 허용. `data/`에 쓴 파일이 WSL에서 보임 | Windows | NF-10, NF-11 | 대기 |

## M1 첫 CSI 수신

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M1.1 | 분석 도구 `pc/tools/session_report.py` | `--log` CSV를 읽어 RX별 pkts/s, lost %, seq 간격 분포, ts_us 지터를 출력. 쌍 0~1과 ±27~±32(쌍 27~37)의 진폭 요약. 정상·빈 파일·깨진 줄 테스트가 `pc/tests/`에 있음 | WSL | NF-01, NF-02 | 대기 |
| M1.2 | RX1 단독 1분 | 90 Hz 이상, 손실 5% 미만. 수신기 출력(pkts, lost, bad)과 CSV를 남김 | 실기기 | NF-01, NF-02 | 대기 |
| M1.3 | RX 3대 동시 1분 | RX마다 90 Hz 이상, 손실 5% 미만. 미달이면 ping 주기를 낮춰 다시 측정하고 원인을 기록 (DESIGN.md §7) | 실기기 | TEST-06, NF-01, NF-02 | 대기 |
| M1.4 | buf 순서·대역폭 확인 | 실제 데이터에서 서브캐리어 0, ±27~±32가 0이거나 깨져 있는지, 쌍 0~1이 깨지는지 확인하고 PIPELINE.md §2.3에 결과를 적음. 실측 패킷 크기 × Hz로 대역폭 계산 | 실기기 | NF-07, PC-18 근거 | 대기 |

## M2 수신기 구조 정리, 원본 기록

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M2.1 | 모듈 분리 | `pc/csi/`(packet, preprocess, detector, sinks)로 나눔 (PIPELINE.md §3.1). `csi_receiver.py`는 CLI 진입점으로 남기고 옵션은 바꾸지 않음. 동작 변화 없이 기존 selftest·테스트가 그대로 통과. 같은 변경에서 `pc/CLAUDE.md`, 루트 CLAUDE.md의 함수 목록, `pipeline-change` Skill, `csi-reviewer`, `scripts/check.sh`의 경로를 고침 | WSL | PC-16 | 대기 |
| M2.2 | raw 기록 | 세션 폴더 `data/<YYYY-MM-DD_HHMM>_sNN/`에 raw.csv(`pc_time,rx,seq,ts_us,rssi,channel,b0..b127`)와 session.json을 씀. 줄 단위 기록. 옵션 이름과 `--log` 유지 여부는 구성안에서 정하고 DESIGN.md §6.2·§6.5와 README를 고침 | WSL | PC-17, PC-05 | 대기 |
| M2.3 | 기록 테스트 | 루프백 테스트에서 raw.csv 열 수 134, 강제 종료 뒤 쓴 줄 보존, session.json 필드 확인. 손실 테스트가 새 구조에서 통과. `session_report.py`가 raw.csv도 읽음 | WSL | TEST-03, TEST-04 | 대기 |
| M2.4 | 실기기 회귀 확인 | Windows에서 RX 3대 1분 raw 기록. `session_report.py` 수치가 M1.3과 같은 수준(RX마다 90 Hz 이상, 손실 5% 미만) | 실기기 | NF-01, NF-02 | 대기 |

## M3 전처리, 감지 개선

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M3.1 | 재배열·고정 마스크 | buf 순서를 물리 순서 -32..31로 바꾸고 51개 마스크 적용 (PIPELINE.md §2.3, §4 단계 4~5). M1.4 결과를 근거로 씀. 인덱스 단위 테스트 | WSL | PC-18 | 대기 |
| M3.2 | Hampel | 서브캐리어별 시간축 Hampel (window 7, 5 MAD). 튐 제거·정상 값 보존 테스트. 시뮬레이터 RX 3대 100 Hz에서 lost가 늘지 않음 (패킷당 1 ms 미만) | WSL | PC-09 | 대기 |
| M3.3 | 이득 정규화 | 패킷별 평균으로 나누는 처리를 켜고 끌 수 있음. 기본값은 구성안에서 정함 | WSL | PC-22 | 대기 |
| M3.4 | 창 판정 | 1 s 창, 0.25 s마다 특징·판정 (Unity 메시지 RX당 4 Hz). calibration 10 s, k 3.0, MOTION 4회·IDLE 3회 연속. `test_sim_e2e.py`와 DESIGN.md §6.5 갱신 | WSL | PC-23, PC-10, PC-11, PC-07 | 대기 |
| M3.5 | reprocess.py | raw.csv를 온라인과 같은 함수로 다시 처리. 같은 입력에서 온라인 결과와 오프라인 결과가 같다는 테스트를 `pc/tests/`에 둠 (`scripts/check.sh`가 같이 돌림). 정답 시각표(M3.6)를 넣으면 오탐률·감지율을 출력 | WSL | PC-19 | 대기 |
| M3.6 | 실측 | HW-04 배치. 세션마다 빈 방 calibration 10 s, 빈 방 5분, 링크에서 1 m 이내 움직임 5분 순서로 측정. 구간 시각을 session.json에 기록 (결정 6). reprocess.py로 정규화 켬/끔, k 값 비교. 빈 방 오탐 1% 미만, 감지 90% 이상 | 실기기 | NF-04, NF-05, HW-04, PC-22 | 대기 |

## M4 라벨 데이터 수집

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M4.1 | 라벨 도구 | 키 입력으로 구간 시작·끝을 찍어 세션 폴더의 labels.csv(`start,end,label`)에 씀. 시각은 `time.time()`. 수신기 루프와 분리된 별도 도구로 만들어 수신 루프를 막지 않음. 라벨 4종(empty, still, walk, arm_up)만 허용. 쓰기·잘못된 키 테스트. 구성안에서 PC-13(`--label` 열)을 유지할지 확인 | WSL | PC-20, PC-13 | 대기 |
| M4.2 | 리샘플링 | reprocess 경로에서 pc_time 기준 100 Hz 격자. 50 ms 미만 빈 곳은 선형 보간, 그보다 길면 창을 버림. 경계 테스트 | WSL | PC-21 | 대기 |
| M4.3 | 수집 세션 1 | 라벨 4종 × 5분 이상. 라벨별 누적 시간이 300 s 이상인지 확인하고 손실률을 기록 | 실기기 | PC-20 | 대기 |
| M4.4 | 수집 세션 2 | 다른 날, 같은 배치. M4.3과 같은 기준 | 실기기 | PC-20 | 대기 |

## M5 동작 분류, 영역 추정

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M5.0 | numpy 결정 | M4 데이터로 표준 라이브러리 특징 계산 시간을 재고 numpy 허용 여부를 정함. DESIGN.md §8, NF-09, `pc/CLAUDE.md`, `csi-reviewer` 의존성 항목을 고침 | WSL | NF-09 | 대기 |
| M5.1 | 특징 | 변동계수, lag-1 자기상관, IQR, 대역 에너지(0.3~1, 1~3, 3~10 Hz). 합성 신호 테스트 | WSL | PC-14 | 대기 |
| M5.2 | 기준선·평가 틀 | 규칙 기반 기준선과 세션 단위 교차 검증(세션 하나 빼고 학습). 학습과 평가에 같은 세션 id가 섞이면 실패하는 단언 (결정 9) | WSL | NF-06 | 대기 |
| M5.3 | 분류기 | 간단한 분류기. 세션 단위 교차 검증으로 3종(still, walk, arm_up) 정확도 70% 이상. 기준선 대비 결과를 기록 | WSL (실측 데이터) | PC-14, NF-06 | 대기 |
| M5.4 | 온라인 분류 | 수신기에서 10 Hz `type: activity` 메시지 송신 (DESIGN.md §6.3). `unity_listen.py`와 e2e 테스트 갱신 | WSL | PC-14 | 대기 |
| M5.5 | 영역 추정 | RX 3대 링크별 점수로 영역·이동 방향 추정. `type: zone` 형식을 DESIGN.md §6.3에 추가하고 받는 쪽 함께 갱신. 실측으로 확인 | WSL, 실기기 | PC-15 | 대기 |

## M6 Unity 표시

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M6.1 | 프로젝트 준비 | `unity/` 안에 프로젝트를 만들고 `ProjectVersion.txt`로 버전 고정 (Unity 6 LTS 추천). Library/·Temp/ 등을 커밋에서 제외. `unity/CLAUDE.md`(수신 스레드·큐 규칙, JSON 형식을 바꿀 때 함께 고칠 곳)를 추가 | Windows | UN-01 | 대기 |
| M6.2 | UDP 수신 | 백그라운드 스레드에서 UDP 6000 수신, 메인 스레드는 큐에서 꺼내 그리기만. 깨진 JSON은 버리고 셈 | Windows | UN-01 | 대기 |
| M6.3 | 표시 | RX 3대의 상태·점수를 함께 표시하고 activity 메시지도 표시. 입력은 `fake_rx.py`로 만든 시뮬레이터 흐름 | Windows | UN-02, UN-03, PC-12 | 대기 |
| M6.4 | 지연 측정 | 메시지 `t`(PC 수신 시각)와 Unity 수신 시각 차이가 100 ms 미만. ESP32와 PC는 시계가 달라서 이 측정은 PC 수신 이후 구간만 잽니다. ESP32 → PC 구간은 ping 왕복 등 별도 방법이 필요함 | 실기기, Windows | NF-03 | 대기 |

## M7 카메라 트래커 (병렬 진행)

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M7.1 | 포즈 형식·트래커 코드 | `pose_format.py`, `pose_tracker.py`, `pose_listen.py`. `tracker/tests` 통과 | WSL | TR-02, TR-06 | 구현 (2026-11-30, ae37833) |
| M7.2 | Windows 설치 | Windows Python에서 `pip install -r tracker/requirements.txt` 후 mediapipe import 확인. Python 버전 기록 | Windows | NF-09 | 대기 |
| M7.3 | 폰 USB 웹캠 | DroidCam USB 모드 등으로 폰을 웹캠으로 연결 (Wi-Fi 전송 금지). 해상도·실제 fps 기록, 장치 번호·백엔드 확인. 카메라는 공간 밖 2.5~3 m, 전신이 화면에 들어옴 | Windows | TR-05, TR-06, TR-07, HW-05 | 대기 |
| M7.4 | 관절 송신 | 관절 33개를 UDP 5006으로 송신하고 `pose_listen.py`로 수신률·visibility 확인 | Windows | TR-02 | 대기 |

## M8 카메라 + Wi-Fi 결합

| 세부 | 내용 | 완료 기준 | 검증 | 요구사항 | 상태 |
| --- | --- | --- | --- | --- | --- |
| M8.1 | 결합 형식 | 결합 메시지(포즈 + Wi-Fi 상태)를 DESIGN.md §6에 정의. 받는 쪽(Unity, 리스너)과 테스트 목록을 적음 | WSL | TR-04 | 대기 |
| M8.2 | 수신기 결합 | 수신기가 UDP 5006을 같은 루프에서 select로 읽고 최근 포즈를 하나 들고 있다가 0.25 s마다 Wi-Fi 상태와 묶어 송신 (PIPELINE.md §3.3, §6). 평균 visibility 0.5 미만이면 마지막 관절을 유지하고 Wi-Fi 상태를 표시. 가짜 포즈 + `fake_rx.py` 테스트 | WSL | TR-03, TR-04 | 대기 |
| M8.3 | Unity 캐릭터 | 결합 메시지로 캐릭터를 움직이고, 가려진 구간에서 Wi-Fi 상태를 표시 | Windows | UN-04 | 대기 |
| M8.4 | 가림 시험 | 실기기 + 카메라로 카메라를 가렸다가 치우는 시험. 가린 구간에서 상태가 유지되고, 치우면 카메라 관절로 돌아오는지 확인 | 실기기, Windows | TR-03, UN-04 | 대기 |
