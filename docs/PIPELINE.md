# CSI 데이터 처리 설계

ESP32가 CSI를 어떤 구조로 Python에 넘기고, Python이 어떤 구조와 순서로 전처리·재처리하는지 정리합니다. Notion "CSI 데이터 처리 설계"와 같은 내용입니다.

## 1. 전체 흐름

```
[ESP32 RX1~3]
  Wi-Fi 드라이버 → wifi_csi_info_t (콜백)
  → 큐 32개 → 송신 태스크 → ASCII 한 줄 → UDP :5005
        │
        ▼
[Python 수신 프로세스]  pc/
  ① 수신·검증  → ② 원본 기록(raw CSV)
  → ③ 전처리 (재배열 → 마스크 → 진폭 → 이상치 제거 → 정규화)
  → ④ 윈도우 특징 (1 s 창, 0.25 s마다)
  → ⑤ 판정 (calibration 기준값 + 연속 판정) / (P3) 동작 분류, 영역 추정
  → ⑥ 출력 (Unity UDP :6000, 화면 상태)

[Python 트래커 프로세스]  tracker/   (P5)
  카메라 → MediaPipe Pose → 관절 JSON → UDP 127.0.0.1:5006 → 수신 프로세스의 결합 단계
```

- 수신 프로세스와 트래커 프로세스를 나눕니다. MediaPipe는 CPU를 많이 써서, 같은 프로세스에 두면 CSI 수신이 밀립니다.
- 두 프로세스 모두 PC 시계(`time.time()`)로 시각을 찍습니다. 결합은 이 시각으로 맞춥니다.

## 2. ESP32에서 Python으로 넘어오는 구조

### 2.1 ESP32 안의 원본 (wifi_csi_info_t)

| 필드 | 쓰는 곳 | 설명 |
| --- | --- | --- |
| `mac` | 펌웨어 | 보낸 쪽 MAC. AP MAC과 같을 때만 넘김 |
| `rx_ctrl.rssi` | 전송 | 수신 세기 (dBm) |
| `rx_ctrl.channel` | 전송 | 채널 |
| `rx_ctrl.timestamp` | 전송 | ESP32 로컬 시계 (µs) |
| `buf`, `len` | 전송 | CSI 원본. int8, 서브캐리어마다 `[허수, 실수]` |
| `first_word_invalid` | 처리 시 고려 | 하드웨어 한계로 buf 앞 4바이트가 깨질 수 있다는 표시 |

### 2.2 UDP 한 줄

```
CSI,<rx_id>,<seq>,<timestamp_us>,<rssi>,<channel>,<len>,<b0> <b1> ... <b127>
```

- 100 Hz, 패킷 약 550 B, RX당 약 0.45 Mbps, RX 3대 합계 약 1.35 Mbps.
- ASCII라서 `nc -ul 5005`만으로도 눈으로 확인할 수 있습니다.

### 2.3 buf 128바이트의 순서 (중요)

classic ESP32, HT20, LLTF 기준으로 buf의 서브캐리어 순서는 물리 순서가 아닙니다.

```
buf 인덱스(쌍):  0 1 2 ... 31 | 32 33 ... 63
서브캐리어 번호: 0 1 2 ... 31 | -32 -31 ... -1
```

- 쓸 수 있는 서브캐리어는 **-26 ~ -1, +1 ~ +26 (52개)**입니다. 0번(DC)은 비어 있고, ±27 ~ ±32는 가드 대역입니다.
- first_word_invalid 때문에 쌍 0, 1(서브캐리어 0, +1)은 값이 깨질 수 있습니다. +1번도 버려서 **51개**를 씁니다.
- "평균 진폭 < 1이면 제외"로 널을 거르는 방식은 가드 대역이 0이 아닐 때 틀립니다. 고정 마스크로 바꿉니다 (PC-18).
- ESPectre의 12개 인덱스 `[4, 8, ..., 60]`이 이 순서를 기준으로 한 것인지는 확인해야 합니다 (PC-08).

## 3. Python 구조

### 3.1 모듈 배치

온라인 처리와 오프라인 재처리가 **같은 함수**를 쓰게 하는 것이 목적입니다.

```
pc/
├─ csi_receiver.py      실행 진입점 (CLI는 DESIGN.md §6.5)
├─ csi/
│  ├─ packet.py         한 줄 파싱 → CsiFrame
│  ├─ preprocess.py     재배열, 마스크, 진폭, Hampel, 정규화
│  ├─ features.py       윈도우 특징 (변동계수, 자기상관, IQR, 대역 에너지)
│  ├─ detector.py       calibration, 기준값, 연속 판정 상태기계
│  ├─ classifier.py     (P3) 동작 분류
│  └─ sinks.py          raw CSV 기록, Unity 송신
├─ reprocess.py         raw CSV → 같은 파이프라인 → 결과/특징 CSV (오프라인)
└─ tests/               루프백, 손실 카운트, 전처리 단위 테스트
```

### 3.2 핵심 자료구조

```py
@dataclass(slots=True)
class CsiFrame:            # 패킷 1개
    pc_time: float         # PC 수신 시각 (s). 모든 결합의 기준
    rx: int
    seq: int
    ts_us: int             # ESP32 시계. 같은 RX 안의 간격 확인용
    rssi: int
    channel: int
    raw: bytes             # int8 128개 그대로 (재처리를 위해 보존)

# RX마다 하나씩
class RxState:
    frames: deque[CsiFrame]          # 최근 1 s (maxlen 100)
    amp: deque[tuple[float, ...]]    # 전처리된 진폭 벡터 (51개 또는 12개)
    stats: 수신 수, 손실 수, 최근 1 s 수신율
    detector: Detector               # 기준값, 상태(IDLE/MOTION), 연속 카운트

@dataclass
class MotionEvent:         # 0.25 s마다 1개 → Unity
    t: float; rx: int; score: float; state: str   # "IDLE" | "MOTION"
```

### 3.3 실행 방식

- **단일 스레드 루프**로 충분합니다. RX 3대 × 100 Hz에서도 패킷당 처리는 1 ms 미만입니다. 구조: recvfrom → 파싱 → 기록 → 전처리 → 0.25 s마다 특징·판정.
- 판정은 패킷마다가 아니라 **0.25 s마다** 합니다. Unity로 가는 메시지도 RX당 4 Hz가 됩니다.
- 소켓 수신 버퍼를 늘립니다 (SO_RCVBUF 1 MB).
- 트래커는 별도 프로세스입니다. 관절 데이터는 UDP 5006으로 받고, 같은 루프에서 select로 함께 읽습니다.

## 4. 전처리 (재처리) 단계

| 단계 | 하는 일 | 이유 | 요구사항 |
| --- | --- | --- | --- |
| 1. 검증 | CSI 접두어, 필드 8개, len == 128, 값 개수 확인. 틀리면 버림 | 깨진 패킷 차단 | PC-02 |
| 2. 시각·손실 | pc_time 기록, seq 간격으로 손실, ts_us 간격으로 지터 확인 | 결합과 품질 측정 | PC-03, PC-04 |
| 3. 원본 기록 | 파싱 직후, 전처리 전에 raw를 CSV에 씀 | 나중에 다시 돌리기 위해 | PC-17 |
| 4. 재배열 | [0..31, -32..-1] → -32..31 물리 순서 | 인접 서브캐리어 비교 | PC-18 |
| 5. 마스크 | 51개(±1~±26, +1 제외)만 남김. 이후 12개 세트 실험 | 널·가드·깨진 값 제거 | PC-18, PC-08 |
| 6. 진폭 | √(허수² + 실수²). 위상은 쓰지 않음 | ESP32 위상은 불안정 | PC-06 |
| 7. 이상치 제거 | 서브캐리어마다 시간축 Hampel (window 7, 5 MAD) | 순간 튐 오탐 방지 | PC-09 |
| 8. 이득 정규화 | 패킷마다 진폭 벡터를 그 평균으로 나눔 (`cv` 점수, 기본 켬). 기본 점수는 패킷별 std/mean이라 이 단계 없이도 이득에 불변 | AGC 영향 제거. 켬/끔 비교 | PC-22 |
| 9. 윈도우 특징 | 1 s 창(100 패킷), 0.25 s마다: 변동계수 평균, lag-1 자기상관, IQR/평균 | 움직임 점수 | PC-06, PC-23 |
| 10. 판정 | 기준값 = 빈 방 10 s의 평균 + k·표준편차. 4회 연속 MOTION, 3회 연속 IDLE | 깜빡임 방지 | PC-07, PC-10, PC-11 |

### P2/P3에서 더하는 단계

| 단계 | 하는 일 | 요구사항 |
| --- | --- | --- |
| 리샘플링 | pc_time 기준 100 Hz 격자. 50 ms 미만 빈 곳은 선형 보간, 길면 그 창을 버림 | PC-21 |
| 대역 에너지 | 서브캐리어 평균 진폭의 FFT. 0.3~1 Hz, 1~3 Hz, 3~10 Hz 에너지 | PC-14 |
| 라벨 연결 | 라벨 구간 파일(start,end,label)과 창의 시각을 맞춤 | PC-20 |
| 영역 추정 | RX 3대의 링크별 점수 비교로 영역과 이동 방향 | PC-15 |

## 5. 원본 기록과 오프라인 재처리

raw를 저장하고 결과는 다시 계산합니다.

```
data/
└─ 2026-12-01_1400_s01/          세션 1개 = 배치·calibration이 같은 한 번의 실험
   ├─ raw.csv                    pc_time,rx,seq,ts_us,rssi,channel,b0..b127
   ├─ labels.csv                 start,end,label   (P2)
   └─ session.json               배치, 채널, ping Hz, 펌웨어 버전, 메모
```

- raw.csv는 수신기가 줄 단위로 씁니다. 강제로 종료해도 쓴 데까지는 남습니다.
- reprocess.py는 raw.csv를 읽어 온라인과 같은 preprocess·features·detector 함수로 다시 계산합니다.
- 라벨은 raw와 분리합니다. 다시 녹화하지 않고 라벨만 고칠 수 있습니다.
- 용량: RX당 시간당 약 200 MB, RX 3대면 약 600 MB.

## 6. 트래커 결합 (P5)

```json
{"type": "pose", "t": 1764400000.123, "joints": [[x, y, z, visibility], ...33개]}
```

- 트래커가 UDP 5006으로 보냅니다. 수신 프로세스는 최근 관절 프레임을 하나 들고 있다가, 0.25 s마다 Wi-Fi 상태와 묶어 Unity로 보냅니다.
- 규칙 (초안): 관절의 평균 visibility가 0.5 이상이면 카메라 관절을 그대로 씁니다. 0.5보다 낮으면 마지막 관절을 유지합니다. 이때 Wi-Fi가 MOTION이면 "움직이는 중", IDLE이면 "정지"로 표시합니다.
