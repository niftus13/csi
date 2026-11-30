"""카메라 + MediaPipe Pose 트래커 (TR-02, TR-04, TR-06). 관절 33개를 UDP로 보낸다 (PIPELINE.md §6).

예) python pose_tracker.py --source 0 --session ..\\data\\s01
"""
import argparse
import csv
import json
import os
import socket
import threading
import time
import urllib.request

import cv2
import mediapipe as mp

from pose_format import csv_header, csv_row, make_msg, parse_addr, parse_source

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
             "pose_landmarker_{m}/float16/latest/pose_landmarker_{m}.task")
BACKENDS = {"auto": cv2.CAP_ANY, "msmf": cv2.CAP_MSMF, "dshow": cv2.CAP_DSHOW}


def model_path(args):
    if args.model_path:
        return args.model_path
    path = os.path.join(HERE, "models", f"pose_landmarker_{args.model}.task")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print("모델 다운로드:", MODEL_URL.format(m=args.model))
        urllib.request.urlretrieve(MODEL_URL.format(m=args.model), path + ".part")
        os.replace(path + ".part", path)  # 받다 끊기면 반쪽 파일이 남지 않게
    return path


class Capture(threading.Thread):
    """별도 스레드로 읽고 최신 프레임 1개만 들고 있는다. t는 프레임을 받은 순간의 time.time()."""

    def __init__(self, source, backend, width, height):
        super().__init__(daemon=True)
        self.cap = cv2.VideoCapture(source, BACKENDS[backend])
        if not self.cap.isOpened():
            raise SystemExit(f"카메라를 열 수 없음: source={source!r} backend={backend}")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cond = threading.Condition()
        self.frame, self.t, self.n = None, 0.0, 0
        self.running = True

    def run(self):
        while self.running:
            ok, frame = self.cap.read()
            t = time.time()
            if not ok:
                time.sleep(0.01)
                continue
            with self.cond:
                self.frame, self.t, self.n = frame, t, self.n + 1
                self.cond.notify()
        self.cap.release()

    def get(self, last_n):
        """last_n 이후 새 프레임을 기다려 (frame, t, n)을 준다. 1초 안에 없으면 None."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.n != last_n, timeout=1.0):
                return None
            return self.frame, self.t, self.n


def draw(frame, image_lms, text, ok):
    h, w = frame.shape[:2]
    if image_lms:
        pts = [(int(u * w), int(v * h)) for u, v, _ in image_lms]
        for c in mp.tasks.vision.PoseLandmarksConnections.POSE_LANDMARKS:
            cv2.line(frame, pts[c.start], pts[c.end], (0, 255, 0) if ok else (0, 165, 255), 2)
        for p in pts:
            cv2.circle(frame, p, 3, (255, 255, 255), -1)
    cv2.putText(frame, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="장치 번호 또는 URL")
    ap.add_argument("--backend", choices=list(BACKENDS), default="auto")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--model", choices=["lite", "full", "heavy"], default="full")
    ap.add_argument("--model-path")
    ap.add_argument("--udp", default="127.0.0.1:5006")
    ap.add_argument("--session", help="이 폴더에 pose.csv 기록")
    ap.add_argument("--vis-threshold", type=float, default=0.5)
    ap.add_argument("--no-preview", action="store_true")
    args = ap.parse_args()

    vision = mp.tasks.vision
    landmarker = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=model_path(args)),
        running_mode=vision.RunningMode.VIDEO, num_poses=1))

    addr = parse_addr(args.udp)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    out, writer = None, None
    if args.session:
        os.makedirs(args.session, exist_ok=True)
        out = open(os.path.join(args.session, "pose.csv"), "a", newline="")
        writer = csv.writer(out)
        if out.tell() == 0:
            writer.writerow(csv_header())

    cap = Capture(parse_source(args.source), args.backend, args.width, args.height)
    cap.start()
    print(f"카메라 {cap.cap.get(cv2.CAP_PROP_FRAME_WIDTH):.0f}x{cap.cap.get(cv2.CAP_PROP_FRAME_HEIGHT):.0f}"
          f" -> UDP {args.udp}" + (f", 기록 {out.name}" if out else ""))

    seq, last_n, last_ts, fps, t_prev = 0, 0, -1, 0.0, time.time()
    try:
        while True:
            got = cap.get(last_n)
            if got is None:
                print("프레임 없음 (1초)")
                continue
            frame, t, last_n = got
            ts = max(int(t * 1000), last_ts + 1)  # VIDEO 모드는 타임스탬프가 계속 커져야 한다
            last_ts = ts
            t0 = time.perf_counter()
            res = landmarker.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), ts)
            infer_ms = (time.perf_counter() - t0) * 1000

            world, image = [], []
            if res.pose_world_landmarks:
                world = [[p.x, p.y, p.z, p.visibility] for p in res.pose_world_landmarks[0]]
                image = [[p.x, p.y, p.visibility] for p in res.pose_landmarks[0]]
            msg = make_msg(seq, t, time.time(), world, image, args.vis_threshold)
            sock.sendto(json.dumps(msg).encode(), addr)
            if writer:
                writer.writerow(csv_row(msg))
                out.flush()
            seq += 1

            now = time.time()
            fps = 0.9 * fps + 0.1 / max(now - t_prev, 1e-6)
            t_prev = now
            if not args.no_preview:
                draw(frame, image, f"{fps:.1f} fps  {infer_ms:.0f} ms  vis {msg['vis_mean']:.2f}  "
                     f"{'OK' if msg['ok'] else 'LOW'}", msg["ok"])
                cv2.imshow("pose_tracker (q: quit)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cap.running = False
        cap.join(timeout=2)
        landmarker.close()
        if out:
            out.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
