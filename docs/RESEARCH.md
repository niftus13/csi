# 조사

조사 결과를 모읍니다. 확인하지 못한 항목은 **(미확인)**으로 표시합니다.

> 이전 조사 내용(ESPectre, ESP32 CSI 관련 프로젝트 등)의 원문은 원본 저장소에 있었고 이번에 가져오지 못했습니다. 요점은 DESIGN.md §2.3, §3.1과 PIPELINE.md에 반영돼 있습니다.

## 1. 휴대폰을 USB 웹캠으로 쓰기 (2026-11-29)

공식 문서 기준이며 실기기 테스트는 하지 않았습니다. 관련 요구사항: TR-06, TR-07, HW-05.

### 결론

- **권장: DroidCam을 USB 모드로 사용** (갤럭시·아이폰 공통). PC에 가상 웹캠 "DroidCam Video"가 생겨 `cv2.VideoCapture(<번호>)`로 받습니다 (TR-06).
- HW-05의 720p 기준을 맞추려면 **DroidCam Pro(유료)**가 필요합니다. 무료 버전은 640x480이고 HD는 워터마크가 붙습니다.
- **Windows 11 "휴대폰과 연결" 카메라는 TR-07과 충돌**합니다. 무선으로 동작하는 것으로 알려져 있고 USB 지원은 확인되지 않았습니다 (미확인).
- DroidCam의 HTTP URL(`http://<폰IP>:4747/video`)은 Wi-Fi 모드용이라 TR-07 때문에 그대로는 못 씁니다. USB 모드에서 `http://127.0.0.1:4747/video`로 받을 수 있는지는 미확인입니다.

### 방법 비교

| 방법 | 대상 폰 | USB | Windows에서 보이는 형태 | OpenCV 수신 | 720p 30fps (HW-05) | TR-07 |
| --- | --- | --- | --- | --- | --- | --- |
| Windows 11 휴대폰과 연결 카메라 | 갤럭시 (Android 10+) | 미확인 (무선으로 알려짐) | 일반 카메라 장치 | 장치 번호 (미확인) | 미확인 | 충돌 가능 |
| DroidCam | 갤럭시, 아이폰 | 지원 | 가상 웹캠 "DroidCam Video" | 장치 번호. Wi-Fi 모드는 `http://IP:4747/video` | Pro 필요 (무료 640x480) | USB 모드면 적합 |
| Camo | 갤럭시, 아이폰 | 지원 | 가상 웹캠 | 장치 번호 (미확인) | 무료 720p로 알려짐 (미확인) | USB 모드면 적합 |
| EpocCam | 아이폰만 | 지원 | 가상 웹캠 | 장치 번호 (미확인) | 미확인 | USB 모드면 적합 |
| Continuity Camera | 아이폰 | - | Mac 전용 | - | - | Windows 불가 |
| NDI HX Camera, VDO.Ninja | 둘 다 | 아님 | 네트워크 스트림 | URL/NDI | - | 충돌 |

### 갤럭시: Windows 11 휴대폰과 연결 카메라

- 요구 사항: Windows 11, Android 10 이상, 폰의 Link to Windows 앱 1.24022.0 이상.
- 설정: Windows 설정 > Bluetooth 및 장치 > 모바일 장치에서 폰 연결 후 "연결된 카메라로 사용" 켜기.
- 연결 방식은 공식 문서에 없음. 무선으로 알려져 있고 USB는 미확인. 해상도, 지연, OpenCV 장치 번호로 열리는지 미확인. 아이폰은 지원하지 않음.

### DroidCam (갤럭시·아이폰 공통)

- PC에 Windows 클라이언트를 설치하면 가상 웹캠 "DroidCam Video"가 생깁니다.
- **갤럭시 USB**: 설정 > 휴대전화 정보 > 소프트웨어 정보 > 빌드번호 7번 눌러 개발자 옵션 → USB 디버깅 켜기 → USB 연결 후 "USB 디버깅 허용". 안 잡히면 USB 옵션을 충전 또는 PTP로 바꾸고, 필요하면 삼성 USB 드라이버 설치. 내부적으로 ADB 사용.
- **아이폰 USB**: PC에 Apple Mobile Device Support 필요. Microsoft Store의 "Apple 장치" 앱이나 iTunes 설치, 폰에서 "이 컴퓨터 신뢰".
- **OpenCV**: 가상 웹캠은 `cv2.VideoCapture(<번호>)`. 번호는 PC 구성에 따라 다름 (미확인).
- **해상도**: 최대 1080p, 720p 권장. 무료는 640x480, Pro는 HD 워터마크 제거.
- 문제 해결: adb.exe 종료, 포트 변경(4848 등), USB 2.0 포트 사용.

### 아이폰 기타 앱

- Camo: USB와 Wi-Fi, Windows 지원. 무료 해상도 미확인.
- EpocCam: iOS 전용, USB·Wi-Fi·NDI, Windows 지원.
- Continuity Camera는 Mac 전용.

### 미확인 목록 (실기기 테스트 필요)

1. 휴대폰과 연결 카메라가 USB로 동작하는지, 해상도와 지연
2. 휴대폰과 연결 카메라를 OpenCV 장치 번호로 열 수 있는지
3. DroidCam USB 모드에서 `http://127.0.0.1:4747/video`로 받을 수 있는지
4. 각 앱의 실제 지연(ms)과 프레임레이트, 720p 30fps 유지 여부
5. Camo와 EpocCam 무료 버전의 해상도 제한
6. 가상 웹캠의 OpenCV 장치 번호와 백엔드(MSMF/DSHOW)

### 출처

- Microsoft: 모바일 장치의 카메라 사용 — https://support.microsoft.com/windows/apps/phonelink/use-your-mobile-device-s-camera
- DroidCam 도움말 — https://www.droidcam.app/help/
- DroidCam 클래식 연결 안내 — https://www.dev47apps.com/droidcam/connect/
- OBS 스마트폰 카메라 가이드 — https://obsproject.com/kb/smartphone-camera-guide
- Camo FAQ — https://reincubate.com/support/camo/camo-faq

## 2. 보유 보드 (2026-11-29)

- ESP32-WROOM-32E: 오리지널 ESP32 칩(Xtensa 듀얼코어, 2.4 GHz 802.11 b/g/n), PCB 안테나. CSI는 LLTF 64 서브캐리어(HT20)를 씁니다.
- 4대 보유 → TX 1 + RX 3 (HW-03). 칩이 같아 칩별 분기(FW-RX-08)는 필요 없습니다.
- 보드의 USB-UART 칩(CP2102 / CH340)은 미확인.
