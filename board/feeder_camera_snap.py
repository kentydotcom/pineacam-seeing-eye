#!/usr/bin/env python3
"""Camera feeder for CPM Harness with an on-demand HIGH-RES snapshot hook (PineaCam Seeing Eye).

CPM Harness owns the camera while it runs (only one program may open it, see docs/04), and lets you
supply your own camera feeder via device.cameraFeederPath in /root/o5_config.json. This feeder speaks
the stdout protocol Harness expects:

    stdout: [u32 LE len][len bytes RGB888 w*h*3]   (args: [width height] [--fps N] [--hmirror] [--vflip])

The sensor is opened at a higher capture resolution (default 1280x960) and each frame is downscaled to the
small size Harness streams to MiniCPM-o 5 (default 512x384). When /tmp/seeingeye/snap.req exists the current
full-resolution frame is written as JPEG to /tmp/seeingeye/snap.jpg (atomic rename) and the request removed.
The Seeing Eye HTTP tools use this so OCR and scene description see sharp, full-size pictures while the
realtime model keeps its light video stream. Set SEEINGEYE_CAP_W/H equal to the stream size to disable scaling.
"""
import os
import struct
import sys
import time

# libmaix native logs go to fd 1; move the frame pipe to a spare fd before importing maix.
PIPE = os.dup(1)
os.dup2(os.open("/dev/null", os.O_WRONLY), 1)

from maix import camera, image  # noqa: E402
from maix._maix.camera import AeMode  # noqa: E402

SNAP_DIR = os.environ.get("SEEINGEYE_SNAP_DIR", "/tmp/seeingeye")
REQ = os.path.join(SNAP_DIR, "snap.req")
OUT = os.path.join(SNAP_DIR, "snap.jpg")
QUALITY = int(os.environ.get("SEEINGEYE_SNAP_QUALITY", "90"))
CAP_W = int(os.environ.get("SEEINGEYE_CAP_W", "1280"))
CAP_H = int(os.environ.get("SEEINGEYE_CAP_H", "960"))

args = sys.argv[1:]
W, H = 512, 384
if len(args) >= 2 and args[0].isdigit():
    W, H = int(args[0]), int(args[1])
    args = args[2:]
FPS = 30
if "--fps" in args:
    FPS = int(args[args.index("--fps") + 1])
if CAP_W < W or CAP_H < H:
    CAP_W, CAP_H = W, H
SCALE = (CAP_W, CAP_H) != (W, H)

cam = camera.Camera(CAP_W, CAP_H, image.Format.FMT_RGB888)
cam.set_fps(FPS)            # constructor fps is ignored on this board
cam.exp_mode(AeMode.Auto)   # set_fps switches exposure to manual; restore auto
if "--hmirror" in args:
    cam.hmirror(1)
if "--vflip" in args:
    cam.vflip(1)

os.makedirs(SNAP_DIR, exist_ok=True)
out = os.fdopen(PIPE, "wb", buffering=0)
last_check = 0.0
try:
    while True:
        img = cam.read(block=False)
        if img is None:
            time.sleep(0.005)
            continue
        now = time.time()
        if now - last_check > 0.1:
            last_check = now
            if os.path.exists(REQ):
                try:
                    tmp = OUT + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(img.to_jpeg(QUALITY).to_bytes())
                    os.replace(tmp, OUT)
                finally:
                    try:
                        os.remove(REQ)
                    except OSError:
                        pass
        small = img.resize(W, H) if SCALE else img
        data = small.to_bytes()
        out.write(struct.pack("<I", len(data)))
        out.write(data)
        out.flush()
except (BrokenPipeError, KeyboardInterrupt):
    pass
finally:
    try:
        cam.close()
    except Exception:
        pass
