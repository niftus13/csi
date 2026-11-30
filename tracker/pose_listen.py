"""pose_tracker가 보내는 UDP를 받아 1초마다 상태를 출력한다 (확인용, 표준 라이브러리만).

예) python pose_listen.py --udp 127.0.0.1:5006
"""
import argparse
import json
import socket
import time

from pose_format import SeqGap, parse_addr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--udp", default="127.0.0.1:5006")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(parse_addr(args.udp))
    sock.settimeout(0.2)
    gap = SeqGap()
    n = n_ok = 0
    d_out = d_rx = 0.0
    lost0, t_print = 0, time.time()
    print(f"수신 대기 {args.udp}")
    while True:
        try:
            data = sock.recv(65535)
            t_rx = time.time()
            msg = json.loads(data)
            gap.update(msg["seq"])
            n += 1
            n_ok += msg["ok"]
            d_out += msg["t_out"] - msg["t"]
            d_rx += t_rx - msg["t"]
        except socket.timeout:
            pass
        except KeyboardInterrupt:
            break
        now = time.time()
        if now - t_print >= 1.0:
            if n:
                print(f"{n / (now - t_print):5.1f} fps  t_out-t {d_out / n * 1000:6.1f} ms  "
                      f"rx-t {d_rx / n * 1000:6.1f} ms  손실 {gap.lost - lost0}  ok {n_ok / n * 100:3.0f}%")
            else:
                print("수신 없음")
            n = n_ok = 0
            d_out = d_rx = 0.0
            lost0, t_print = gap.lost, now


if __name__ == "__main__":
    main()
