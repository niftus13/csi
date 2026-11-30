# 트래커 지침 (tracker/)

카메라 + MediaPipe Pose → 관절 33개 → UDP 127.0.0.1:5006. 요구사항 TR-*, 단계 P5 (M7, M8).

## 구조
- `pose_format.py`: 메시지·CSV 형식 순수 함수. mediapipe·cv2를 import하지 않는다. 테스트는 이 파일을 대상으로 한다.
- `pose_tracker.py`: 카메라·MediaPipe 실행. Windows Python에서만 돈다.
- `pose_listen.py`: 수신 확인용, 표준 라이브러리만.
- 의존성은 `requirements.txt`의 mediapipe, opencv-python, numpy만 (NF-09). 추가하려면 먼저 묻는다.

## 규칙
- 카메라 입력은 장치 번호 또는 URL을 그대로 받는다 (TR-06). 특정 카메라·앱에 맞춘 분기를 넣지 않는다.
- 폰 영상은 USB로만 받는다 (TR-07). CSI_AP Wi-Fi로 영상을 보내는 기능이나 기본값을 만들지 않는다.
- 시각은 `time.time()`으로 찍는다. 수신기와 같은 PC 시계여야 결합된다.
- 포즈 메시지 형식(PIPELINE.md §6)을 바꾸면 `pose_listen.py`와 수신기 결합 코드, 문서를 같이 고친다.

## 검증
- `tracker/tests/`의 unittest는 `pose_format.py`만 import해서 WSL에서도 돈다. `scripts/check.sh`가 같이 돌린다.
- WSL에서는 카메라·MediaPipe를 확인할 수 없다. Windows에서 실행해 보기 전에는 "확인함"이라고 보고하지 않는다.
- `models/`(다운로드한 .task)는 커밋하지 않는다.
