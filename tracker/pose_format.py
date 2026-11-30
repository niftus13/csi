"""포즈 메시지·CSV 형식 (PIPELINE.md §6). mediapipe/cv2 없이 쓰는 순수 함수."""
N_JOINTS = 33


def parse_source(s):
    """'0' -> 0 (장치 번호), 그 외는 URL 문자열 그대로 (TR-06)."""
    s = str(s).strip()
    return int(s) if s.isdigit() else s


def parse_addr(s):
    host, port = s.rsplit(":", 1)
    return host, int(port)


def vis_mean(vis):
    return sum(vis) / len(vis) if vis else 0.0


def make_msg(seq, t, t_out, world, image, threshold):
    """world: [[x,y,z,vis]]*33, image: [[u,v,vis]]*33. 사람이 없으면 둘 다 []."""
    present = len(world) == N_JOINTS and len(image) == N_JOINTS  # 하나라도 모자라면 CSV 열이 어긋남
    vm = vis_mean([w[3] for w in world]) if present else 0.0
    return {
        "type": "pose", "seq": seq, "t": t, "t_out": t_out,
        "ok": present and vm >= threshold, "vis_mean": vm,
        "world": [list(w) for w in world] if present else [],
        "image": [list(i) for i in image] if present else [],
    }


def csv_header():
    cols = ["t", "seq", "ok", "vis_mean"]
    for j in range(N_JOINTS):
        cols += [f"{j}_{k}" for k in ("wx", "wy", "wz", "vis", "u", "v")]
    return cols


def csv_row(msg):
    row = [f"{msg['t']:.6f}", msg["seq"], int(msg["ok"]), f"{msg['vis_mean']:.4f}"]
    if msg["world"]:
        for (x, y, z, v), (u, vv, _) in zip(msg["world"], msg["image"]):
            row += [f"{x:.5f}", f"{y:.5f}", f"{z:.5f}", f"{v:.4f}", f"{u:.5f}", f"{vv:.5f}"]
    else:
        row += [""] * (6 * N_JOINTS)
    return row


class SeqGap:
    """seq 간격으로 손실 수를 센다. seq가 뒤로 가면 트래커 재시작으로 보고 다시 시작."""

    def __init__(self):
        self.last = None
        self.lost = 0

    def update(self, seq):
        if self.last is not None and seq > self.last:
            self.lost += seq - self.last - 1
        self.last = seq  # shortcut: 로컬 UDP라 순서 뒤바뀜은 없다고 본다. seq가 뒤로 가면 재시작
