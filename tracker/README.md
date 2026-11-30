# tracker/ (P5, 구현, Windows 실행 미확인)

카메라 + MediaPipe Pose 트래커 자리. 관절 33개를 UDP 127.0.0.1:5006으로 보냅니다 (PIPELINE.md §6).

- Windows Python에서 실행. 필요 패키지: `mediapipe`, `opencv-python` (numpy 포함, NF-09)
- 2026-11-29 확인: PyPI `mediapipe` 1.2.3의 휠은 `py3-none-win_amd64`(Python 버전 무관 태그)라 Python 3.14에도 설치될 것으로 보이나, 설치·import는 아직 하지 않았습니다.
- 카메라 입력은 장치 번호 또는 URL (TR-06). 폰 영상은 USB로만 (TR-07, RESEARCH.md §1)
