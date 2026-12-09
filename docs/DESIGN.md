# ESP32 Wi-Fi CSI 모션 보조 시스템 설계

ESP32 4대(TX 1 + RX 3)로 Wi-Fi CSI를 수집해 사람의 움직임을 감지하고, 카메라(MediaPipe Pose) 모션 트래킹을 보조하는 개인 프로젝트의 설계 문서입니다. Notion 개발 문서(개요, 계획서, 배치도, 데이터 정의서)와 같은 내용입니다. 요구사항은 [REQUIREMENTS.md](REQUIREMENTS.md), CSI 처리 세부는 [PIPELINE.md](PIPELINE.md), 마일스톤은 [MILESTONES.md](MILESTONES.md), 조사는 [RESEARCH.md](RESEARCH.md)를 봅니다.

## 1. 개요

ESP32 한 대가 Wi-Fi 신호를 내보내고 다른 세 대가 그 신호의 채널 상태 정보(CSI)를 측정합니다. PC가 CSI 변화로 움직임과 동작을 판단하고, 카메라 스켈레톤이 가려질 때 이를 보완해 Unity 캐릭터에 반영합니다.

### 1.1 핵심 결정 사항

| 항목 | 결정 |
| --- | --- |
| 보드 | ESP32-WROOM-32E 4대 (TX 1 + RX 3). 추가 구매 없음 |
| 신호원(TX) | 공유기 대신 ESP32 soft-AP. 채널 6, HT20 고정, 인터넷 없는 폐쇄망 |
| 트래픽 | 각 RX가 AP에 100 Hz로 ping을 보내고, 응답 프레임에서 CSI를 읽음 |
| 펌웨어 | ESP-IDF v5.x, TX/RX 공용 프로젝트 `firmware/csi_node`. 역할은 Kconfig로 선택 |
| PC 처리 | Python 표준 라이브러리만 사용 (`pc/csi_receiver.py`). 진폭 변동계수로 움직임 점수 계산 |
| 메인 트래커 | 카메라 + MediaPipe Pose (Windows PC의 Python) |
| 카메라 | 전용 웹캠이 생기기 전까지 갤럭시/아이폰을 USB 웹캠으로 사용 |
| 시각화 | Unity. PC에서 UDP 127.0.0.1:6000으로 JSON 수신 |
| 실행 환경 | Windows PC 1대 (`heo`). 개발은 WSL `/home/ubuntu/workspace/csi`. 수신기는 Windows Python에서 실행 (WSL2 NAT는 외부 UDP를 받지 못함) |

### 1.2 용어

- **CSI (Channel State Information)**: Wi-Fi 신호가 공간을 지나며 서브캐리어마다 얼마나 약해지고 틀어졌는지를 나타내는 값. 사람이 움직이면 변합니다.
- **TX / RX**: TX는 신호를 내보내는 보드(soft-AP), RX는 신호를 받아 CSI를 측정하는 보드.
- **링크**: TX와 RX를 잇는 신호 경로. 지금 구성은 링크 3개(TX–RX1, TX–RX2, TX–RX3).
- **LLTF / 서브캐리어**: CSI를 뽑는 프레임 구간(Legacy Long Training Field)과 그 안의 64개 주파수 성분.
- **움직임 점수**: 최근 50 패킷(0.5초) 동안 서브캐리어별 진폭의 표준편차÷평균을 구해 평균낸 값.
- **Calibration**: 빈 방에서 점수를 모아 RX별 움직임 기준값(threshold)을 정하는 과정.

## 2. 목표와 범위

카메라(MediaPipe Pose)가 메인 트래커가 되어 스켈레톤을 추적하고, Wi-Fi CSI가 이를 보조하는 "라이트 모션캡처" 시스템을 만듭니다. 결과는 Unity 캐릭터로 보여줍니다.

- 카메라: 관절 좌표 (정밀)
- Wi-Fi CSI: 움직임 유무, 강도, 동작 종류 (거친 정보). 카메라가 가려지거나 끊길 때 보완에 씁니다.

| ID | 목표 | 단계 |
| --- | --- | --- |
| G0 | TX 1 + RX 3으로 CSI를 안정적으로 수신한다 | P0 |
| G1 | 링크 1개로 사람의 움직임을 감지한다 | P1 |
| G2 | ML 학습용 라벨 데이터를 수집한다 | P2 |
| G3 | 링크 1개로 동작 종류(정지/걷기/팔 동작)를 분류한다 | P3 |
| G4 | 결과를 Unity에 실시간으로 표시한다 | P4 |
| G5 | 카메라 스켈레톤을 Wi-Fi로 보조한다 | P5 |

### 2.1 하는 것

- ESP32 4대(TX 1 + RX 3)로 폐쇄망 테스트베드 구축
- RX 3대의 링크별 점수로 대략의 영역과 이동 방향 추정 (PC-15, P3)
- CSI 수신, 움직임 감지, 라벨 데이터 수집, 동작 분류
- Unity 표시, 카메라 스켈레톤과 결합

### 2.2 지금은 하지 않는 것

- 절대 좌표 추정, 다인원 추적
- CSI 위상(phase) 보정
- 카메라 깊이(z) 보정. 필요하면 iPhone ARKit을 나중에 추가합니다 (Mac + Xcode 필요).

### 2.3 현실적인 한계

- ESP32 CSI만으로 cm 단위 좌표나 3D 리깅은 불가능합니다.
- ESP32 안테나는 1개(1x1)입니다. 공간 정보는 보드 수, 즉 링크 수로만 늘어납니다. 지금은 링크 3개입니다.
- CSI 위상은 불안정합니다. 진폭(amplitude)만 씁니다.

## 3. 단계별 계획

| 단계 | 내용 | 완료 기준 | 막혀 있는 것 |
| --- | --- | --- | --- |
| P0 | 환경 구축, TX 1 + RX 3에서 CSI 수신 (RX1 단독 확인 후 3대) | RX당 90 Hz 이상, 손실 5% 미만, 1분 연속 | ESP-IDF 설치, 보드 연결 |
| P1 | 링크 1개로 움직임 감지 | 빈 방 오탐 1% 미만, 1 m 이내 움직임 90% 이상 감지 | P0 |
| P2 | 라벨 데이터 수집 | 동작 4종 × 5분 이상 CSV | P1 |
| P3 | 링크 1개로 동작 분류, RX 3대로 영역 추정 | 3종 분류 정확도 70% 이상 | P2 데이터 |
| P4 | Unity 연동 | 지연 100 ms 미만으로 상태 표시 | Unity 프로젝트 생성 |
| P5 | 카메라 결합 | 카메라 가림 구간에서 Wi-Fi로 상태 유지 | 없음 (카메라는 스마트폰으로 대체) |

### 3.1 P1 개선 계획

ESPectre(Wi-Fi 움직임 센서 오픈소스)가 같은 점수 방식을 쓰며 아래 4가지를 더 합니다. GPL-3.0이라 코드는 복사하지 않고 아이디어만 다시 구현합니다.

1. 서브캐리어 12개 고정 세트만 사용
2. Hampel 필터(window 7, 5 MAD)로 순간 튐 제거
3. 연속 판정: 움직임 4회 연속이면 MOTION, 정지 3회 연속이면 IDLE
4. Calibration 기본 시간 5초 → 10초

### 3.2 P3 동작 분류 방식 (초안)

- P2에서 라벨을 붙여 모은 CSV로 학습합니다. 라벨: empty, still, walk, arm_up.
- 특징: 윈도우별 움직임 점수, 점수의 자기상관, 서브캐리어 진폭 분산.
- 규칙 기반(점수 크기와 주기)으로 시작하고, 이후 간단한 분류기(kNN 등)로 바꿉니다.

## 4. 배치

```
               ←────── 1.5 m ──────→
          ┌────────── RX2 ──────────┐  ↑
          │            ·            │  │
         TX ·······(사람)········· RX1 1.5 m
          │            ·            │  │
          └────────── RX3 ──────────┘  ↓
                       ▲
                       │ 2.5~3 m
                    [카메라]   (링크 TX–RX1과 수직 방향)

   [PC]  공간 밖. CSI_AP Wi-Fi 접속, 폰 카메라는 USB로 연결
```

| 장치 | 위치 | 높이 | 방향 | 연결 |
| --- | --- | --- | --- | --- |
| TX (ESP32 soft-AP) | 왼쪽 변의 가운데 | 약 1 m | PCB 안테나가 RX 쪽을 향함 | USB 전원 |
| RX1 (ESP32 STA, id 0) | 오른쪽 변의 가운데 (TX에서 1.5 m) | 약 1 m | PCB 안테나가 TX를 향함 | USB 전원, Wi-Fi로 CSI 전송 |
| RX2 (ESP32 STA, id 1) | 위쪽 변의 가운데 | 약 1 m | PCB 안테나가 TX를 향함 | USB 전원, Wi-Fi로 CSI 전송 |
| RX3 (ESP32 STA, id 2) | 아래쪽 변의 가운데 (카메라 시야를 가리지 않게) | 약 1 m | PCB 안테나가 TX를 향함 | USB 전원, Wi-Fi로 CSI 전송 |
| 카메라 (폰) | 공간 아래쪽 밖, 링크 TX–RX1과 수직 방향 | 가슴 높이 | 공간 전체가 화면에 들어오게 | USB로 PC 연결 |
| PC | 공간 밖 | - | - | `CSI_AP` Wi-Fi |

배치 규칙:

- TX와 RX1을 마주 보는 두 변의 가운데에, RX2·RX3을 나머지 두 변의 가운데에 둡니다. 링크 3개가 공간을 서로 다른 방향으로 가로지릅니다.
- RX는 모두 PCB 안테나가 TX를 향하게 고정합니다. 위·아래 RX는 TX를 비스듬히 보므로 방향을 따로 맞춥니다.
- 사람이 링크 가까이에서 움직일수록 CSI 변화가 큽니다.
- 보드는 고정합니다. 보드가 움직여도 CSI가 변합니다.
- 실험 중에는 배치를 바꾸지 않습니다. 바꾸면 calibration과 수집 데이터를 다시 만들어야 합니다.
- 폰 영상은 반드시 USB로 받습니다. `CSI_AP` Wi-Fi로 보내면 영상 트래픽이 CSI 측정을 방해합니다.

## 5. 네트워크 구성

```
[ESP32 TX: soft-AP "CSI_AP", ch 6 고정, HT20, 인터넷 없음]
     ▲ ping 100 Hz × 3        │ ping 응답 = CSI 원천
     │                         ▼
[ESP32 RX1~3] ── CSI (UDP :5005, AP 경유) ──▶ [PC]
                                                  │ csi_receiver.py
                                                  │ UDP 127.0.0.1:6000 (JSON)
                                                  ▼
                                               [Unity]
[폰 카메라] ── USB ──▶ [PC] tracker (MediaPipe Pose) ── UDP 127.0.0.1:5006 ──▶ csi_receiver.py
```

| 항목 | 값 |
| --- | --- |
| SSID / 비밀번호 | `CSI_AP` / `123456789` (실험용 기본값) |
| 채널 / 대역폭 | 6 / HT20 |
| AP 주소 | 192.168.4.1 (ESP32 soft-AP 기본) |
| PC 주소 | DHCP로 받음. 보통 192.168.4.2. RX 설정의 `PC IP`에 넣음 |
| 접속 수 | RX 3 + PC = 4대 (최대 8) |
| CSI 수신 포트 | UDP 5005 |
| Unity 포트 | UDP 6000 (PC 내부) |
| 트래커 포트 | UDP 5006 (PC 내부, P5) |
| 예상 트래픽 | RX 3대 합계 약 1.35 Mbps (RX당 패킷 약 550 B × 100 Hz = 약 0.45 Mbps) |

## 6. 데이터 형식

관계형 DB는 쓰지 않습니다. 데이터는 UDP 메시지로 오가고, 학습용 데이터는 CSV 파일로 저장합니다.

```
ESP32 RX ──(1) CSI 패킷, UDP :5005──▶ csi_receiver.py ──(3) JSON, UDP :6000──▶ Unity
                                        │
                                        └──(2) CSV 로그 (--log)
```

### 6.1 CSI 패킷 (ESP32 RX → PC)

ASCII 한 줄, 패킷 1개에 CSI 프레임 1개.

```
CSI,<rx_id>,<seq>,<timestamp_us>,<rssi>,<channel>,<len>,<b0> <b1> ... <b(len-1)>
```

| 순서 | 필드 | 타입 | 설명 | 예 |
| --- | --- | --- | --- | --- |
| 0 | 고정 문자열 | text | 항상 `CSI` | CSI |
| 1 | rx_id | int | RX 보드 번호 (Kconfig `RX id`) | 1 |
| 2 | seq | uint32 | RX가 받아들인 CSI의 순번(콜백에서 매김). 큐 넘침·전송 실패도 간격으로 보여 손실을 셈 | 1024 |
| 3 | timestamp_us | uint32 | ESP32 로컬 시계(µs). 같은 RX 안에서만 의미 있음 | 51234567 |
| 4 | rssi | int8 | 수신 세기(dBm) | -42 |
| 5 | channel | uint8 | 수신 채널 | 6 |
| 6 | len | uint16 | 뒤에 오는 값 개수. LLTF는 128 | 128 |
| 7 | b0 ~ b(len-1) | int8 목록 | 공백 구분. 서브캐리어마다 `[허수, 실수]` 쌍, 64개 | 0 0 3 -4 ... |

- 진폭 = √(허수² + 실수²). PC가 계산합니다.
- 형식이 틀리거나 `len`과 값 개수가 다르면 PC가 버립니다.

### 6.2 CSV 로그 (ML 학습용)

> 변경 예정 (PC-17): 진폭 대신 raw CSI(int8 128개)를 세션 폴더의 raw.csv에 저장하고, 진폭은 다시 계산합니다. PIPELINE.md §5. 아래는 현재 형식입니다.

`python pc/csi_receiver.py --log data.csv`. 헤더 줄은 없고, 줄 단위로 써서 강제 종료해도 잃지 않습니다.

| 순서 | 컬럼 | 타입 | 설명 |
| --- | --- | --- | --- |
| 0 | pc_time | float (초, 소수 6자리) | PC 수신 시각 (Unix time). 모든 센서의 공통 시간축 |
| 1 | rx | int | RX 보드 번호 |
| 2 | seq | int | RX 순번 |
| 3 | rssi | int | 수신 세기(dBm) |
| 4~67 | amp0 ~ amp63 | float (소수 2자리) | 서브캐리어별 진폭 |
| 68 | label | text | 동작 라벨 (`--label`, P2) |

라벨 값 (P2): `empty`(빈 방), `still`(가만히 있음), `walk`(걷기), `arm_up`(팔 올리고 내리기).

### 6.3 Unity 메시지 (PC → Unity, UDP 127.0.0.1:6000)

움직임 메시지 (P1):

```json
{"rx": 1, "t": 1764400000.123, "score": 0.021, "motion": true}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| rx | int | RX 보드 번호 |
| t | float | PC 시각 (Unix time, 초) |
| score | float | 움직임 점수. 기본(`--score autocorr`)은 패킷별 서브캐리어 간 변동계수의 lag-1 자기상관(-1~1), `--score cv`는 서브캐리어별 시간축 변동계수 평균 |
| motion | bool | 점수가 calibration 기준값을 넘으면 true |

동작 분류 메시지 (P3, 10 Hz):

```json
{"type": "activity", "t": 1764400000.123, "activity": "walk", "confidence": 0.7}
```

### 6.4 펌웨어 설정값 (Kconfig `CSI Node Config`)

| 항목 | 기본값 | 역할 | 설명 |
| --- | --- | --- | --- |
| Node role | RX | 공통 | TX(soft-AP) 또는 RX(CSI 수집). TX 빌드는 `sdkconfig.tx` |
| AP SSID | CSI_AP | 공통 | TX와 RX가 같아야 함 |
| AP password | 123456789 | 공통 | 8자 이상, WPA2 |
| Fixed Wi-Fi channel | 6 | 공통 | 1~13 |
| PC IP | 192.168.4.2 | RX | CSI를 보낼 PC 주소 |
| PC UDP port | 5005 | RX | |
| RX id | 1 | RX | 보드마다 다르게 (RX1~3에 0/1/2) |
| Ping rate | 100 | RX | 1~200 Hz. CSI 샘플링 속도를 정함 |

### 6.5 수신기 실행 옵션 (`pc/csi_receiver.py`)

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| --host / --port | 0.0.0.0 / 5005 | CSI 수신 주소 |
| --unity-host / --unity-port | 127.0.0.1 / 6000 | Unity 송신 주소 |
| --window | 50 | 점수 계산 창 크기(패킷 수). 100 Hz에서 0.5초 |
| --k | 3.0 | 기준값 = calibration 평균 + k × 표준편차 |
| --calib | 5.0 | calibration 시간(초). 10초로 늘릴 예정 |
| --score | autocorr | 점수 방식. `autocorr`: 패킷마다 고정 마스크 51개의 std/mean, 창 안에서 lag-1 자기상관. `cv`: 이전 방식 |
| --gain-norm / --no-gain-norm | 켬 | `cv` 점수에서 패킷별 이득 정규화 (PC-22). `autocorr`는 원래 이득에 불변이라 영향 없음 |
| --log | 없음 | CSV 저장 경로 |
| --selftest | - | 하드웨어 없이 파서와 감지기 검증 |

## 7. 위험과 대응

| 위험 | 영향 | 대응 |
| --- | --- | --- |
| ESP32 AGC 때문에 진폭 크기가 출렁임 | 오탐 | 변동계수(이득에 무관한 값) 사용, RSSI도 함께 기록 |
| 같은 채널을 쓰는 주변 Wi-Fi 간섭 | 노이즈 | 채널 선정(1/6/11), 폐쇄 공간에서 실험 |
| ESP-IDF 버전에 따른 CSI API 차이 | 빌드 실패 | v5.x 한 버전으로 고정 |
| WSL2 NAT 때문에 외부 UDP를 못 받음 | 수신 안 됨 | 수신기는 Windows Python으로 실행 |
| 폰 영상을 `CSI_AP` Wi-Fi로 보냄 | CSI 손실·지터 증가 | 폰 영상은 USB로만 받음 |
| soft-AP 한 대가 RX 3대의 ping 300쌍/s를 감당하지 못함 | 샘플링 속도 저하 | TEST-06에서 RX별 실측. 부족하면 ping 주기를 낮춤 |
| 환경·배치가 바뀜 | 분류 정확도 하락 | 세션마다 calibration, 배치 고정 |

## 8. 남은 결정

| 항목 | 상태 |
| --- | --- |
| 메인 트래커 | 결정됨: 카메라 + MediaPipe Pose (2026-11-29) |
| 보드 구성 | 결정됨: 보유한 ESP32-WROOM-32E 4대로 TX 1 + RX 3 구성 (2026-11-29) |
| ESP-IDF 버전 | 결정됨: v5.5.6 (2026-11-29 최신 v5.x stable, 기본안). TX/RX 빌드 확인 |
| 수신기에 numpy 허용 | 결정 필요 (`tracker/`는 이미 필요). 2026-11-30: M5.0에서 정하기로 함. 그 전까지 표준 라이브러리만 (MILESTONES.md 결정 8) |
| 트래커 결합 위치 | 결정됨: 수신기가 UDP 5006을 같은 루프에서 select로 읽음 (PIPELINE.md §3.3). 결합 메시지 형식은 M8.1에서 §6에 추가 (2026-11-30, MILESTONES.md 결정 11) |
| Unity 프로젝트 | 결정됨: `unity/` 안, Unity 6 LTS 추천, M6.1에서 설치 버전으로 고정 (2026-11-30, MILESTONES.md 결정 10) |
| Windows 세션 데이터 위치 | 결정됨: Windows에서 WSL 저장소 경로(`\\wsl.localhost\...`)로 실행해 저장소 `data/`에 바로 기록. M0.4에서 확인 (2026-11-30, MILESTONES.md 결정 3) |

## 9. 저장소 구조

```
csi/
├─ docs/                 DESIGN.md, REQUIREMENTS.md, PIPELINE.md, MILESTONES.md, RESEARCH.md
├─ firmware/csi_node/    ESP-IDF, TX/RX 공용 펌웨어
├─ pc/csi_receiver.py    수신, 감지, CSV 로그, Unity 송신
├─ pc/csi/               모듈 (M2에서 분리)
├─ pc/tests/             루프백, 손실 카운트, 전처리 테스트
├─ unity/                (P4)
├─ tracker/              (P5)
└─ README.md             실행 방법
```
