# 펌웨어 지침 (firmware/csi_node)

TX/RX 공용 ESP-IDF 펌웨어. 요구사항 FW-CFG-*, FW-TX-*, FW-RX-*. 작업 절차는 `firmware-change` Skill.

## 구조
- 한 소스 `main/main.c`, 역할은 Kconfig `CSI_ROLE_TX` / `CSI_ROLE_RX` (FW-CFG-01). 역할별 코드는 `#if CONFIG_CSI_ROLE_*` 안에 둔다.
- 설정값은 `main/Kconfig.projbuild`에 두고 코드에 상수로 박지 않는다. TX와 RX가 공유하는 값(SSID, 비밀번호, 채널)은 한 항목을 같이 쓴다 (FW-CFG-02).
- TX 전용 기본값은 `sdkconfig.tx`, 공통은 `sdkconfig.defaults`. `sdkconfig`, `build*/`는 커밋하지 않는다.
- 툴체인은 ESP-IDF v5.5.6 하나 (NF-08). 다른 버전 API를 쓰지 않는다.

## RX 실시간 규칙
- CSI 콜백(`csi_cb`)은 Wi-Fi 태스크에서 돈다. 막히는 호출(로그, 소켓, malloc, 대기 있는 큐 전송)을 넣지 않는다. 큐에 복사만 하고, 가득 차면 버리고 `s_q_drops`를 센다 (FW-RX-04).
- 필터: AP MAC에서 나에게 온 유니캐스트만, LLTF만 (FW-RX-03). 필터를 바꾸면 PC 쪽 손실·속도 기준(NF-01, NF-02)에 영향이 있다고 보고한다.
- `seq`는 콜백에서 매긴다. 큐에서 버린 패킷도 PC에서 손실로 보이게 하기 위해서다.

## 출력 형식
- UDP 한 줄 `CSI,<rx_id>,<seq>,<timestamp_us>,<rssi>,<channel>,<len>,<b0> ... <b127>` (PIPELINE.md §2.2, DESIGN.md §6.1).
- 형식을 바꾸면 `pc/csi_receiver.py`의 `parse_line`, `make_line`, `pc/tools/fake_rx.py`, 관련 테스트를 같은 변경에서 고친다.
- buf 순서와 first_word_invalid(PIPELINE.md §2.3)는 PC에서 처리한다. 펌웨어에서 재배열하지 않는다.

## 검증
- `scripts/check.sh --firmware`로 TX, RX를 둘 다 빌드한다 (TEST-05). 새 경고가 없어야 한다.
- 빌드 성공은 실기기 동작 확인이 아니다. 보드로 확인하기 전까지 요구사항 상태는 "구현"으로 둔다.
- 실기기 확인은 `field-session` Skill 절차를 따른다.
