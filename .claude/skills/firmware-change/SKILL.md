---
name: firmware-change
description: ESP32 TX/RX 펌웨어(firmware/csi_node의 main.c, Kconfig, sdkconfig)를 만들거나 고칠 때 사용한다. Wi-Fi 설정, CSI 콜백·필터, ping, UDP 출력 형식, 재부팅 처리 작업에 적용한다.
---

# 펌웨어 변경

## 목적
TX/RX 공용 펌웨어를 고치면서 실시간 규칙(콜백 비차단)과 PC 쪽 형식 호환을 지키고, 빌드로 검증한다.

## 절차
1. 요구사항 확인: 해당 FW-* ID와 상태를 docs/REQUIREMENTS.md에서 찾는다. 바꾸려는 동작이 TX, RX, 공통 중 어디인지 정한다.
2. 기존 코드 조사: `firmware/csi_node/main/main.c`의 해당 `#if CONFIG_CSI_ROLE_*` 블록, `Kconfig.projbuild`, `sdkconfig.defaults`, `sdkconfig.tx`를 읽는다. ESP-IDF v5.5.6 API인지 `~/esp/esp-idf/components`에서 확인한다.
3. 영향 확인:
   - 설정값 추가 → Kconfig 항목 + DESIGN.md §6.4 표.
   - UDP 형식 변경 → `pc/csi_receiver.py`(`parse_line`, `make_line`), `pc/tools/fake_rx.py`, `pc/tests/`, PIPELINE.md §2.2, DESIGN.md §6.1.
   - CSI 필터·ping 주기 변경 → NF-01(90 Hz), NF-02(5%) 기준에 주는 영향.
4. 구현: 콜백에는 큐 복사만 둔다. 상수 대신 `CONFIG_CSI_*`를 쓴다. 주석에 FW-* ID를 단다.
5. 검증:
   - `scripts/check.sh --firmware` (TX, RX 빌드 + PC 테스트). 빌드 로그에서 main.c 경고를 확인한다.
   - 형식을 바꿨으면 PC 테스트가 새 형식으로 통과하는지 본다.
   - 실기기 확인이 필요한 변경이면 `field-session` Skill의 측정 항목을 보고에 적는다.
6. 문서: REQUIREMENTS.md 상태를 고친다. 빌드만 했으면 "구현", 보드로 확인했으면 "완료" + 날짜·방법.
7. 보고: 바뀐 동작, 빌드 결과, 실기기에서 확인할 것, 남은 위험.
