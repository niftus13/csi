#!/usr/bin/env python3
"""CSI 수신기: UDP로 ESP32 RX의 CSI를 받아 움직임을 판정하고 Unity로 보낸다.

표준 라이브러리만 사용 (NF-09). Windows Python에서 실행 (NF-10).
형식은 docs/DESIGN.md §6.1~§6.5.
"""
import argparse
import json
import math
import socket
import statistics
import sys
import time
from collections import deque

CSI_LEN = 128


def parse_line(text):
    """'CSI,rx,seq,ts,rssi,ch,len,b0 b1 ...' -> dict. 형식이 틀리면 None (PC-02)."""
    parts = text.strip().split(",")
    if len(parts) != 8 or parts[0] != "CSI":
        return None
    try:
        rx, seq, ts, rssi, ch, n = (int(p) for p in parts[1:7])
        vals = [int(v) for v in parts[7].split()]
    except ValueError:
        return None
    if n != len(vals) or n != CSI_LEN or any(v < -128 or v > 127 for v in vals):
        return None
    return {"rx": rx, "seq": seq, "ts_us": ts, "rssi": rssi, "channel": ch, "vals": vals}


def amplitudes(vals):
    """[허수, 실수] 쌍 -> 서브캐리어 64개 진폭 (buf 순서 그대로)."""
    return [math.hypot(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)]


REORDER = 32  # seq가 이만큼 안쪽으로 줄면 늦게 온 패킷, 더 줄면 재부팅


class LossCounter:
    """RX별 seq 간격으로 손실을 센다 (PC-04). 손실로 센 seq가 늦게 오면 되돌리고, 크게 줄면 재부팅으로 보고 다시 시작."""

    def __init__(self):
        self.pkts = 0
        self.lost = 0
        self.last = None
        self.missing = set()  # 최근 REORDER 안에서 손실로 센 seq

    def update(self, seq):
        self.pkts += 1
        last = self.last
        if last is not None and seq <= last:
            if seq in self.missing:  # 앞에서 손실로 센 패킷이 늦게 옴
                self.missing.discard(seq)
                self.lost -= 1
                return
            if seq > last - REORDER:
                # 중복. shortcut: last < REORDER일 때의 재부팅도 여기로 와서 seq가 last를 넘을 때까지 손실을 안 세고,
                # 재부팅 seq가 missing에 닿으면 늦게 온 것으로 본다. 접속 0.3 s 안에 끊겨야 생긴다.
                # 잦아지면 재부팅 표시(예: ts_us 감소)로 구분
                return
            self.missing.clear()  # 재부팅: seq가 0부터 다시
        elif last is not None and seq > last + 1:
            self.lost += seq - last - 1
            self.missing = {s for s in self.missing if s > seq - REORDER}
            self.missing.update(range(max(last + 1, seq - REORDER), seq))
        self.last = seq


# 고정 마스크 (PIPELINE.md §2.3, PC-18): buf 쌍 2..26 = +2..+26, 38..63 = -26..-1.
# DC(쌍 0), first_word_invalid로 깨질 수 있는 +1(쌍 1), 가드 ±27~±32를 뺀 51개. 재배열은 아직 안 함
LIVE = tuple(range(2, 27)) + tuple(range(38, 64))


def spatial_cv(amps):
    """패킷 하나의 서브캐리어 간 변동계수 std/mean. AGC가 패킷 전체를 k배 해도 그대로다 (PC-22, ESPectre turbulence)."""
    xs = [amps[i] for i in LIVE]
    m = sum(xs) / len(xs)
    if m <= 0.0:
        return 0.0
    return math.sqrt(max(0.0, sum(x * x for x in xs) / len(xs) - m * m)) / m


def lag1_autocorr(xs):
    """lag-1 자기상관. 분산이 0이면 0. 잡음은 패킷끼리 독립이라 0 근처, 움직임은 이어져서 1 근처."""
    n = len(xs)
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs)
    if var <= 0.0:
        return 0.0
    return sum((xs[i] - m) * (xs[i + 1] - m) for i in range(n - 1)) / var


class Detector:
    """움직임 점수 + RX별 calibration (PC-06, PC-07).

    score="autocorr"(기본): 패킷마다 spatial_cv, 창 안에서 lag-1 자기상관.
    score="cv": 서브캐리어별 시간축 변동계수 평균(이전 방식). gain_norm이면 패킷마다 평균 진폭으로 나눈다 (PC-22).
    """

    def __init__(self, window=50, k=3.0, calib_s=5.0, score="autocorr", gain_norm=True):
        if score not in ("autocorr", "cv"):
            raise ValueError(f"unknown score {score!r}")
        self.window = window
        self.k = k
        self.calib_s = calib_s
        self.kind = score
        self.gain_norm = gain_norm
        self.amps = deque(maxlen=window)   # cv: 진폭 벡터, autocorr: spatial_cv 값
        self.calib_scores = []
        self.t0 = None
        self.threshold = None

    def score(self):
        if len(self.amps) < self.window:
            return None
        if self.kind == "autocorr":
            return lag1_autocorr(self.amps)
        # statistics.pstdev는 패킷당 ~5 ms라 RX 3대 × 100 Hz를 못 따라간다. 합으로 직접 계산
        n = self.window
        cvs = []
        cols = list(zip(*self.amps))
        for i in LIVE:
            col = cols[i]
            m = sum(col) / n
            if m > 0.0:
                var = max(0.0, sum(x * x for x in col) / n - m * m)
                cvs.append(math.sqrt(var) / m)
        return sum(cvs) / len(cvs) if cvs else 0.0

    def update(self, t, amps):
        """진폭 벡터 하나를 넣고 (score, motion) 반환. calibration 중이면 motion=None."""
        if self.kind == "autocorr":
            self.amps.append(spatial_cv(amps))
        elif self.gain_norm:
            g = sum(amps[i] for i in LIVE) / len(LIVE)
            self.amps.append([a / g for a in amps] if g > 0.0 else amps)
        else:
            self.amps.append(amps)
        s = self.score()
        if s is None:
            return None, None
        if self.threshold is None:
            if self.t0 is None:
                self.t0 = t
            self.calib_scores.append(s)
            if t - self.t0 >= self.calib_s and len(self.calib_scores) >= 2 * self.window:
                mu = statistics.fmean(self.calib_scores)
                self.threshold = mu + self.k * statistics.pstdev(self.calib_scores)
            return s, None
        return s, s > self.threshold


def make_line(rx, seq, vals, ts=0, rssi=-40, ch=6):
    return f"CSI,{rx},{seq},{ts},{rssi},{ch},{len(vals)}," + " ".join(map(str, vals))


def run(args):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
    sock.bind((args.host, args.port))
    sock.settimeout(1.0)
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    unity = (args.unity_host, args.unity_port)
    log = open(args.log, "a", buffering=1, newline="") if args.log else None  # 줄 단위 (PC-05)

    loss, det = {}, {}
    bad = 0
    last_print = time.time()
    print(f"listening udp {args.host}:{args.port} -> unity {unity}", flush=True)
    try:
        while True:
            try:
                data, _ = sock.recvfrom(4096)
            except socket.timeout:
                data = None
            now = time.time()  # PC-03
            if data:
                f = parse_line(data.decode("ascii", "replace"))
                if f is None:
                    bad += 1
                else:
                    rx = f["rx"]
                    loss.setdefault(rx, LossCounter()).update(f["seq"])
                    amps = amplitudes(f["vals"])
                    if log:
                        log.write(f"{now:.6f},{rx},{f['seq']},{f['rssi']},"
                                  + ",".join(f"{a:.2f}" for a in amps) + "\n")
                    d = det.setdefault(rx, Detector(args.window, args.k, args.calib, args.score, args.gain_norm))
                    score, motion = d.update(now, amps)
                    if motion is not None:  # PC-12
                        msg = {"rx": rx, "t": round(now, 3), "score": round(score, 5), "motion": motion}
                        out.sendto(json.dumps(msg).encode(), unity)
            if now - last_print >= 1.0:
                rows = [f"rx{rx} pkts={c.pkts} lost={c.lost}"
                        + (" calib" if det[rx].threshold is None else f" thr={det[rx].threshold:.4f}")
                        for rx, c in sorted(loss.items())]
                print(" | ".join(rows) or "waiting...", f"bad={bad}", flush=True)
                last_print = now
    except KeyboardInterrupt:
        pass
    finally:
        if log:
            log.close()


def selftest():
    import random
    rnd = random.Random(0)
    base = [rnd.randint(-30, 30) for _ in range(CSI_LEN)]

    # TEST-01 파서
    f = parse_line(make_line(1, 7, base))
    assert f and f["rx"] == 1 and f["seq"] == 7 and f["vals"] == base
    assert parse_line(make_line(1, 7, base[:-2])) is None                       # len 128 아님
    assert parse_line(make_line(1, 7, base).replace(",128,", ",126,")) is None  # len 불일치
    assert parse_line("CSX" + make_line(1, 7, base)[3:]) is None
    assert parse_line("CSI,1,2,3") is None
    assert parse_line(make_line(1, 7, base[:-1] + [200])) is None               # int8 범위 밖
    assert len(amplitudes(base)) == 64 and amplitudes([3, 4] * 64)[0] == 5.0

    # TEST-02 감지기: 정지(±1 노이즈)로 calibration -> 정지 오탐 없음, 움직임은 감지, AGC 배율 변화는 오탐 아님
    phase = [rnd.uniform(0, 2 * math.pi) for _ in range(64)]

    def frame(t, moving=False, agc=1.0):
        # 움직임: 서브캐리어마다 1 Hz로 천천히 바뀌는 배율 (실제 움직임처럼 시간상 이어짐)
        vals = []
        for i in range(0, CSI_LEN, 2):
            g = agc * (1 + 0.4 * math.sin(2 * math.pi * t + phase[i // 2]) if moving else 1.0)
            vals += [max(-128, min(127, round(v * g) + rnd.randint(-1, 1))) for v in base[i:i + 2]]
        return amplitudes(vals)

    def run_case(**kw):
        # calib 1 s(겹친 창 100개, 독립 창 2개)면 기준값이 시드에 따라 흔들려 autocorr 오탐이 60%까지 났다. CLI 기본값 5 s
        d = Detector(window=50, k=3.0, calib_s=5.0, **kw)
        t = 0.0
        while d.threshold is None:
            d.update(t, frame(t))
            t += 0.01
        still = [d.update(t + i * 0.01, frame(t + i * 0.01))[1] for i in range(300)]
        t += 3.0
        moving = [d.update(t + i * 0.01, frame(t + i * 0.01, moving=True))[1] for i in range(300)]
        t += 3.0
        agc = [d.update(t + i * 0.01, frame(t + i * 0.01, agc=rnd.uniform(0.7, 1.3))) for i in range(300)][50:]
        return (sum(still) / len(still), sum(moving[50:]) / len(moving[50:]),
                sum(m for _, m in agc) / len(agc), sum(s for s, _ in agc) / len(agc) / d.threshold)

    res = {}
    for name, kw in (("autocorr", {}), ("cv+gain", {"score": "cv"})):
        fp, hit, _, _ = res[name] = run_case(**kw)
        assert fp < 0.05, f"{name} false positive {fp:.2%}"
        assert hit > 0.9, f"{name} detection {hit:.2%}"
    res["cv"] = run_case(score="cv", gain_norm=False)  # AGC 비교용
    # AGC 배율 ±30%: autocorr는 오탐 없음. cv는 이득 정규화가 점수를 기준값 근처로 되돌리지만(PC-22),
    # 양자화 잡음의 상대 크기가 배율에 따라 바뀌어 완전히 0은 아니다
    assert res["autocorr"][2] < 0.05, f"autocorr AGC false positive {res['autocorr'][2]:.2%}"
    assert res["cv+gain"][3] < 1.3, f"cv+gain AGC score/threshold {res['cv+gain'][3]:.2f}"
    assert res["cv"][3] > 2.0, f"cv without gain norm AGC score/threshold {res['cv'][3]:.2f}"

    lc = LossCounter()
    for s in (0, 1, 2, 5, 6):
        lc.update(s)
    assert (lc.pkts, lc.lost) == (5, 2)

    # 마스크: 쌍 0, 1과 가드(27..37)는 점수에 안 들어감. spatial_cv는 배율에 불변
    amp = [10.0 + (i % 5) for i in range(64)]
    broken = [99.0, 0.0] + amp[2:27] + [50.0] * 11 + amp[38:]
    assert spatial_cv(amp) == spatial_cv(broken) > 0.0
    assert abs(spatial_cv([a * 1.7 for a in amp]) - spatial_cv(amp)) < 1e-12
    assert spatial_cv([0.0] * 64) == 0.0
    d = Detector(window=2, score="cv")
    d.amps.extend([[0.0, 99.0] + [10.0] * 62, [50.0, 1.0] + [10.0] * 62])
    assert d.score() == 0.0
    # 자기상관: 상수 0, 번갈아 음수, 천천히 변하면 양수
    assert lag1_autocorr([1.0] * 10) == 0.0
    assert lag1_autocorr([1.0, -1.0] * 10) < -0.9
    assert lag1_autocorr([math.sin(i / 10) for i in range(100)]) > 0.9
    try:
        Detector(score="bad")
        raise AssertionError("unknown score accepted")
    except ValueError:
        pass
    print("selftest ok (" + ", ".join(f"{n}: still fp={a:.1%} hit={b:.1%} agc fp={c:.1%} agc score/thr={r:.2f}"
                                       for n, (a, b, c, r) in res.items()) + ")")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=5005)
    p.add_argument("--unity-host", default="127.0.0.1")
    p.add_argument("--unity-port", type=int, default=6000)
    p.add_argument("--window", type=int, default=50, help="점수 창 크기(패킷 수)")
    p.add_argument("--k", type=float, default=3.0, help="기준값 = 평균 + k*표준편차")
    p.add_argument("--calib", type=float, default=5.0, help="calibration 시간(초)")
    p.add_argument("--score", choices=("autocorr", "cv"), default="autocorr",
                   help="autocorr: 서브캐리어 간 변동계수의 lag-1 자기상관, cv: 시간축 변동계수(이전 방식)")
    p.add_argument("--gain-norm", action=argparse.BooleanOptionalAction, default=True,
                   help="cv 점수에서 패킷별 이득 정규화 (PC-22). autocorr는 원래 이득에 불변")
    p.add_argument("--log", help="CSV 저장 경로")
    p.add_argument("--selftest", action="store_true", help="하드웨어 없이 파서·감지기 검증")
    args = p.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
