# 프로젝트 공통 지침

ESP32 Wi-Fi CSI 모션 보조 시스템. TX 1 + RX 3 → PC 수신기 → Unity, 카메라 트래커가 보조.
설계 [docs/DESIGN.md](docs/DESIGN.md), 데이터 처리 [docs/PIPELINE.md](docs/PIPELINE.md), 요구사항 [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md), 단계 [docs/MILESTONES.md](docs/MILESTONES.md).
폴더별 지침: [firmware/CLAUDE.md](firmware/CLAUDE.md), [pc/CLAUDE.md](pc/CLAUDE.md), [tracker/CLAUDE.md](tracker/CLAUDE.md).

## 작업 전
- 큰 작업은 구성안을 먼저 내고, 승인을 받은 뒤 구현한다.
- 관련 코드와 해당 요구사항 ID(FW-*, PC-*, TR-*, NF-*, TEST-*), 세부 마일스톤(docs/MILESTONES.md의 M1.2 등)을 먼저 찾는다. 완료 기준은 세부 마일스톤 표를 따른다.
- 형식(UDP 한 줄, Unity JSON, 포즈 JSON, CSV 열)을 바꾸는 작업이면 보내는 쪽과 받는 쪽을 모두 찾는다.
- 요구사항이 불명확하거나 "결정 필요" 상태면 추측하지 말고 묻는다.

## 구현
- 요청한 범위만 완결되게 바꾼다. 무관한 리팩터링은 하지 않는다.
- 기존 구조와 이름을 따른다. 새 함수를 만들기 전에 `parse_line`, `amplitudes`, `make_line`, `LossCounter`, `Detector`, `pose_format.py`를 먼저 본다.
- 코드 주석에 요구사항 ID나 문서 절(예: `PIPELINE.md §2.3`)을 붙여 근거를 남긴다.
- 오류를 숨기거나 성공처럼 처리하지 않는다. 깨진 패킷은 버리고 개수를 센다.
- 의존성은 NF-09를 따른다: `pc/`는 표준 라이브러리만, `tracker/`만 mediapipe·opencv-python·numpy.
- Wi-Fi 비밀번호 기본값은 실험용이다. 다른 비밀값을 코드나 로그에 넣지 않는다.

## 실행 환경
- 개발·빌드·테스트는 WSL (`/home/ubuntu/workspace/csi`). ESP-IDF v5.5.6은 `~/esp/esp-idf`.
- 실제 수신기와 트래커는 Windows Python에서 실행한다 (NF-10, WSL2 NAT는 외부 UDP를 못 받음).
- 보드는 usbipd로 WSL에 붙인다 (README §3).

## 검증
- 한 번에 돌리기: `scripts/check.sh` (selftest + `pc/tests` + `tracker/tests`). 펌웨어까지: `scripts/check.sh --firmware`.
- Stop 훅이 `pc/`·`tracker/`·`scripts/` 변경이 있을 때 `scripts/check.sh`를 자동으로 돌린다. 실패하면 고친 뒤 끝낸다.
- 시뮬레이터 검증(fake_rx)은 실기기 검증이 아니다. 실기기로 확인하지 않은 항목은 "구현"이나 "미검증"으로 둔다.
- 테스트를 지우거나 단언을 약하게 해서 통과시키지 않는다.

## 문서 동기화
- 요구사항 상태가 바뀌면 docs/REQUIREMENTS.md 표의 상태·비고를 같은 변경에서 고친다. 비고에 날짜와 검증 방법을 쓴다.
- 데이터 흐름이 바뀌면 Notion "데이터 흐름" 페이지의 ⚠️(설계와 다른 점)도 갱신 대상이다. 갱신하지 못했으면 보고에 적는다.

## 완료 보고
- 바뀐 것
- 돌린 명령과 결과 (실패는 출력 그대로)
- 돌리지 못한 검증과 이유 (실기기, Windows, 펌웨어 빌드 등)
- 남은 위험, 사용자가 정할 것
