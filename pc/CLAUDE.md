# PC 수신기 지침 (pc/)

수신 → 파싱 → 기록 → 전처리 → 판정 → Unity 송신. 요구사항 PC-*, TEST-01~04. 작업 절차는 `pipeline-change` Skill.

## 구조
- 진입점 `csi_receiver.py`. CLI(DESIGN.md §6.5)는 유지한다. 옵션을 바꾸면 README와 테스트의 호출도 고친다.
- 목표 구조는 PIPELINE.md §3.1 (`pc/csi/` 모듈 분리, M2). 분리 전까지는 기존 함수 이름(`parse_line`, `amplitudes`, `LossCounter`, `Detector`, `make_line`)을 유지한다. 테스트가 이 이름을 쓴다.
- 온라인 처리와 오프라인 재처리(`reprocess.py`, PC-19)는 같은 함수를 쓴다. 한쪽에만 있는 처리를 만들지 않는다.
- 표준 라이브러리만 쓴다 (NF-09). numpy는 M5에서 결정할 때까지 쓰지 않는다.

## 실시간 규칙
- 단일 스레드 루프다. 패킷당 처리는 1 ms 미만이어야 한다 (RX 3대 × 100 Hz). `statistics.pstdev`를 패킷마다 부르면 5 ms라 유실이 났다 (PC-06 비고).
- 무거운 계산을 넣으면 시뮬레이터로 RX 3대 100 Hz에서 lost가 늘지 않는지 확인한다.
- 시각은 `time.time()`(PC 시계)로 찍는다. 트래커와 결합하는 기준이다.

## 데이터 규칙
- buf 순서: 쌍 0..31 = 서브캐리어 0..31, 쌍 32..63 = -32..-1 (PIPELINE.md §2.3). 쌍 0, 1은 first_word_invalid로 깨질 수 있다.
- 깨진 줄은 버리고 `bad`로 센다. 예외로 루프를 죽이지 않는다.
- CSV는 줄 단위로 쓴다 (PC-05). 열을 바꾸면 PIPELINE.md §5와 test_sim_e2e의 열 수 단언을 같이 고친다.
- Unity JSON(DESIGN.md §6.3)을 바꾸면 `tools/unity_listen.py`, `unity/README.md`를 같이 고친다.

## 테스트
- 위치: 파서·감지기는 `--selftest`, 소켓 경로는 `pc/tests/` (unittest). 새 처리 단계마다 정상·경계·깨진 입력 테스트를 둔다.
- 테스트 이름에 조건과 기대 결과를 쓴다. 포트는 `free_udp_port()`로 잡고 고정 포트를 쓰지 않는다.
- 고정 sleep 대신 수신이나 출력 줄을 기다린다. 난수는 시드를 고정한다.
- 하드웨어 없는 검증 도구: `tools/fake_rx.py`(RX 시뮬레이터, 손실·움직임 주입), `tools/unity_listen.py`.
