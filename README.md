# ESP32 Wi-Fi CSI 모션 보조 시스템

ESP32 4대(TX 1 + RX 3)로 Wi-Fi CSI를 모아 움직임을 감지하고, 카메라 트래킹을 보조합니다.
설계는 [docs/DESIGN.md](docs/DESIGN.md), 요구사항은 [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

```
docs/                설계 문서
firmware/csi_node/   ESP-IDF TX/RX 공용 펌웨어
pc/csi_receiver.py   CSI 수신·감지·CSV 로그·Unity 송신 (표준 라이브러리만)
pc/tests/            루프백(TEST-03), 손실 카운트(TEST-04)
unity/  tracker/     P4, P5 자리
```

## 1. 툴체인 (WSL)

ESP-IDF **v5.5.6** 하나로 고정합니다 (NF-08). 위치 `~/esp/esp-idf`.

```bash
sudo apt-get install -y git wget flex bison gperf python3-venv python3-pip cmake ninja-build \
    ccache libffi-dev libssl-dev dfu-util libusb-1.0-0
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32
. ~/esp/esp-idf/export.sh      # 새 터미널마다
```

## 2. 펌웨어 빌드

역할은 Kconfig `CSI Node Config > Node role`. RX가 기본이고 TX는 `sdkconfig.tx`를 덧씌웁니다.

```bash
cd firmware/csi_node
# RX
idf.py -B build_rx -D SDKCONFIG=build_rx/sdkconfig build
# TX
idf.py -B build_tx -D SDKCONFIG=build_tx/sdkconfig -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.tx" build
```

RX 보드마다 `RX id`를 0/1/2로 바꿉니다:
`idf.py -B build_rx -D SDKCONFIG=build_rx/sdkconfig menuconfig` → CSI Node Config → RX id. PC IP가 192.168.4.2가 아니면 여기서 고칩니다.

## 3. 플래싱 (WSL + usbipd)

WSL은 USB를 직접 보지 못합니다. Windows PowerShell(관리자)에서 보드를 WSL에 붙입니다.

```powershell
winget install usbipd          # 처음 한 번
usbipd list                    # CP210x / CH340 장치의 BUSID 확인
usbipd bind --busid <BUSID>    # 처음 한 번 (관리자)
usbipd attach --wsl --busid <BUSID>
```

WSL에서:

```bash
ls /dev/ttyUSB*                               # 보이면 연결됨
idf.py -B build_rx -D SDKCONFIG=build_rx/sdkconfig -p /dev/ttyUSB0 flash monitor
```

`/dev/ttyUSB0` 권한 오류가 나면 `sudo usermod -aG dialout $USER` 후 WSL을 다시 시작합니다.

## 4. 수신기 실행 (Windows Python)

WSL2 NAT는 외부 UDP를 받지 못하므로 **수신기는 Windows Python에서 실행**합니다 (NF-10).
PC를 `CSI_AP` Wi-Fi(비밀번호 `123456789`)에 연결한 뒤, PowerShell에서:

```powershell
python pc\csi_receiver.py                 # UDP 5005 수신, Unity 127.0.0.1:6000 송신
python pc\csi_receiver.py --log data.csv  # CSV 기록 (DESIGN.md §6.2)
python pc\csi_receiver.py --selftest      # 하드웨어 없이 검증
```

세션 데이터가 WSL 저장소의 `data/`에 바로 쌓이도록 Windows에서는 WSL 경로(`\\wsl.localhost\<배포판>\home\ubuntu\workspace\csi`)로 이동해 실행합니다 (MILESTONES.md 결정 3).

처음 5초(`--calib`)는 빈 방에서 calibration합니다. Windows 방화벽이 UDP 5005를 묻으면 허용합니다.
수신 확인만 하려면 `nc -ul 5005`도 됩니다 (ASCII 한 줄 형식).

## 5. 테스트

```bash
python3 pc/csi_receiver.py --selftest          # TEST-01, TEST-02
python3 -m unittest discover -s pc/tests -v    # TEST-03, TEST-04
```

한 번에: `scripts/check.sh` (위 두 개 + `tracker/tests`), 펌웨어 빌드까지 `scripts/check.sh --firmware`.
Claude Code 하네스(지침 `CLAUDE.md`, Skill·Agent·Stop 훅 `.claude/`)도 이 스크립트를 씁니다.

보드 없이 수신기 확인 (RX 3대 시뮬레이션, 터미널 3개):

```bash
python3 pc/csi_receiver.py --calib 5 --log data/sim_test.csv
python3 pc/tools/unity_listen.py --duration 65
python3 pc/tools/fake_rx.py --rx 3 --rate 100 --duration 60 --motion 20-30:0 --motion 40-50 --loss 0.02
```
