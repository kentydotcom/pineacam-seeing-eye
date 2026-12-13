#!/usr/bin/env python3
"""Touchscreen feeder for CPM Harness: shows Harness' 640x480 UI frame plus a big high-contrast Seeing Eye banner.

Same stdin protocol as the stock feeder_display.py ([u32 LE len][RGB888 640x480]); additionally, when the tool
server has written /tmp/seeingeye/status.json recently, a large-type banner is drawn over the bottom of the screen:
  red    = STOP / hazard      amber = CAUTION / unsure / error      black+yellow = information / result
(for low-vision users and for people filming the demo). Set via device.displayFeederPath in o5_config.json.

  python3 feeder_display_overlay.py --selftest out.jpg   # render a sample banner to a file, no display needed
"""
import json
import os
import signal
import struct
import sys
import time

from maix import display, image

W, H = 640, 480
STATUS = os.environ.get("SEEINGEYE_STATUS", "/tmp/seeingeye/status.json")
SHOW_DONE_SECONDS = float(os.environ.get("SEEINGEYE_BANNER_SECONDS", "25"))
SHOW_WORKING_SECONDS = 45

WHITE = image.Color.from_rgb(255, 255, 255)
BLACK = image.Color.from_rgb(0, 0, 0)
YELLOW = image.Color.from_rgb(255, 230, 0)
RED = image.Color.from_rgb(200, 0, 0)
AMBER = image.Color.from_rgb(255, 176, 0)
CJK_FONT = os.environ.get("SEEINGEYE_FONT", "/maixapp/share/font/SourceHanSansCN-Regular.otf")
BIG, SMALL = "", ""          # font names; "" = built-in ASCII-only font
BIG_SCALE, SMALL_SCALE = 2.2, 1.3


def init_fonts():
    """Load a CJK font (read-only, shipped with MaixPy) so Chinese answers show on the screen too."""
    global BIG, SMALL, BIG_SCALE, SMALL_SCALE
    try:
        if os.path.exists(CJK_FONT):
            if image.load_font("se_big", CJK_FONT, 40) == 0 and image.load_font("se_small", CJK_FONT, 26) == 0:
                BIG, SMALL, BIG_SCALE, SMALL_SCALE = "se_big", "se_small", 1.0, 1.0
    except Exception as e:  # keep the ASCII font
        print("[feeder_display_overlay] CJK font unavailable:", e, file=sys.stderr, flush=True)


LEVELS = {"stop": (RED, WHITE), "caution": (AMBER, BLACK), "info": (BLACK, YELLOW)}


def tw(s, scale, font):
    return image.string_size(s, scale, 2, font).width()


def wrap(text, scale, max_w, max_lines, font=""):
    """Greedy wrap by character (works for Chinese as well as English)."""
    lines, cur = [], ""
    for word in text.replace("\n", " ").split(" "):
        trial = (cur + " " + word).strip()
        if tw(trial, scale, font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        if tw(word, scale, font) <= max_w:
            cur = word
            continue
        for ch in word:                     # a word wider than the line: split by character
            if tw(cur + ch, scale, font) > max_w and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "..."
    return lines


def load_status():
    try:
        st = json.load(open(STATUS, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    age = time.time() - float(st.get("at", 0))
    if st.get("state") == "working" and age < SHOW_WORKING_SECONDS:
        return st
    if st.get("state") in ("done", "error") and age < SHOW_DONE_SECONDS:
        return st
    return None


def draw_banner(img, st):
    bg, fg = LEVELS.get(st.get("level"), LEVELS["info"])
    if st.get("state") == "working":
        bg, fg = BLACK, WHITE
    top = H - 190
    img.draw_rect(0, top, W, H - top, bg, -1)
    img.draw_rect(0, top, W, 6, fg, -1)
    y = top + 14
    head = str(st.get("headline") or "")
    for ln in wrap(head, BIG_SCALE, W - 24, 2, BIG):
        img.draw_string(12, y, ln, fg, scale=BIG_SCALE, thickness=2, font=BIG)
        y += int(image.string_size(ln, BIG_SCALE, 2, BIG).height()) + 6
    detail = str(st.get("detail") or "")
    if detail and y < H - 30:
        lh = int(image.string_size("Ag", SMALL_SCALE, 2, SMALL).height()) + 6
        room = max(1, (H - 8 - y) // lh)
        for ln in wrap(detail, SMALL_SCALE, W - 24, room, SMALL):
            img.draw_string(12, y, ln, fg, scale=SMALL_SCALE, thickness=2, font=SMALL)
            y += lh
    return img


def _stop(*_):
    global _running
    _running = False


_running = True


def selftest(path):
    init_fonts()
    data = bytes((x * 255 // W) & 255 for _ in range(H) for x in range(W) for _c in range(3))
    img = image.from_bytes(W, H, image.Format.FMT_RGB888, data, copy=True)
    for st in ({"state": "done", "level": "stop", "headline": "STOP: stairs going down, left (11 o'clock)", "detail": "about 3 steps away. Bear right, confirm with your cane."},
               {"state": "done", "level": "info", "headline": "Keys: left (11 o'clock), about 3 steps", "detail": "metal key ring on the table, 到桌子左边"}):
        draw_banner(img, st)
        img.save(path.replace(".jpg", "_%s.jpg" % st["level"]))
        img = image.from_bytes(W, H, image.Format.FMT_RGB888, data, copy=True)
    print("saved")


def main():
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    init_fonts()
    disp = display.Display(width=W, height=H)
    frame_len = W * H * 3
    raw = sys.stdin.buffer
    n, t0, last_poll, st = 0, time.time(), 0.0, None
    try:
        while _running:
            hdr = raw.read(4)
            if not hdr or len(hdr) < 4:
                break
            (ln,) = struct.unpack("<I", hdr)
            if ln != frame_len:
                remain = ln
                while remain > 0:
                    chunk = raw.read(min(remain, 1 << 20))
                    if not chunk:
                        return
                    remain -= len(chunk)
                continue
            data = raw.read(ln)
            if len(data) < ln:
                break
            try:
                img = image.from_bytes(W, H, image.Format.FMT_RGB888, data, copy=True)
                now = time.time()
                if now - last_poll > 0.25:
                    last_poll, st = now, load_status()
                if st:
                    draw_banner(img, st)
                disp.show(img)
                n += 1
            except BrokenPipeError:
                break
            except Exception as e:
                print("[feeder_display_overlay] show failed:", e, file=sys.stderr, flush=True)
    finally:
        print("[feeder_display_overlay] %d frames in %.1fs" % (n, time.time() - t0), file=sys.stderr, flush=True)
        try:
            disp.close()
        except Exception:
            pass


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
    else:
        main()
