#!/usr/bin/env python3
"""Standalone capture (only when CPM Harness is NOT running): python3 snap_once.py out.jpg [w h]

Follows docs/04: writes our PID to /maixapp/modelbest/run/busy while the camera is open,
and close()s the camera before any model request is made by the caller.
"""
import os
import sys
import time

BUSY = "/maixapp/modelbest/run/busy"
out_path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/seeingeye/snap.jpg"
W, H = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (1280, 960)
wrote_busy = False
if not os.path.exists(BUSY):
    try:
        with open(BUSY, "w") as f:
            f.write(str(os.getpid()))
        wrote_busy = True
    except OSError:
        pass
try:
    from maix import camera, image
    cam = camera.Camera(W, H, image.Format.FMT_RGB888)
    try:
        img = None
        t0 = time.time()
        n = 0
        while time.time() - t0 < 4 and n < 15:   # let auto-exposure settle
            f = cam.read()
            if f is not None:
                img = f
                n += 1
        if img is None:
            sys.exit("no frame")
        data = img.to_jpeg(90).to_bytes()
    finally:
        cam.close()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    print(out_path, len(data))
finally:
    if wrote_busy:
        try:
            if open(BUSY).read().strip() == str(os.getpid()):
                os.remove(BUSY)
        except OSError:
            pass
