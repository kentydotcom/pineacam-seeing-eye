#!/usr/bin/env python3
"""PineaCam Seeing Eye - CPM Harness HTTP custom tools (stdlib only, listens on 127.0.0.1:8791).

POST /describe     {"question": "...", "detail": "short|full"}   what is in front of me (hazards first)
POST /read         {"question": "...", "kind": "sign|menu|letter|label|any"}   read text in full (OCR)
POST /find         {"target": "my keys"}                          where is it: clock direction, distance, turn
POST /check_path   {}                                             is the way ahead clear? stop/caution/clear/unsure
POST /repeat       {}                                             say the last answer again (no new photo)
GET  /health, /status, /debug_last

Harness POSTs the model-generated arguments as JSON and feeds the response body to MiniCPM-o 5, which speaks it.
Every call grabs ONE sharp snapshot (via the camera feeder while Harness runs, else standalone), calls MAP
models (MiniCPM-OCR for text, MiniCPM-V for scenes) and writes a status file that the touchscreen overlay shows.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load_env(path):
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass


load_env(os.environ.get("SEEINGEYE_ENV", os.path.join(HERE, "seeingeye.env")))

import map_client  # noqa: E402

PORT = int(os.environ.get("SEEINGEYE_PORT", "8791"))
SNAP_DIR = os.environ.get("SEEINGEYE_SNAP_DIR", "/tmp/seeingeye")
STATUS_FILE = os.path.join(SNAP_DIR, "status.json")
OCR_MODEL = os.environ.get("SEEINGEYE_OCR_MODEL", "MiniCPM-OCR-1.0")
VLM_MODEL = os.environ.get("SEEINGEYE_VLM_MODEL", "MiniCPM-V-4.7-35B-A3B")
USE_OCR = os.environ.get("SEEINGEYE_USE_OCR", "1") == "1"
MAX_READ_CHARS = int(os.environ.get("SEEINGEYE_MAX_READ_CHARS", "1800"))
STEP_M = 0.7  # one walking step, metres
SAFETY = ("Seeing Eye is an AI aid: it can miss glass, wires, low or moving objects. Keep using your cane or guide "
          "dog and never rely on it alone near stairs, roads or drops.")
LOCK = threading.Lock()
LAST = {"text": None, "at": 0.0}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- status file for the touchscreen overlay
def set_status(state, tool, headline="", detail="", level="info"):
    try:
        os.makedirs(SNAP_DIR, exist_ok=True)
        tmp = STATUS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"state": state, "tool": tool, "headline": headline, "detail": detail,
                       "level": level, "at": time.time()}, f, ensure_ascii=False)
        os.replace(tmp, STATUS_FILE)
    except OSError:
        pass


# ---------------------------------------------------------------- camera
def harness_running():
    """True only if the Harness binary itself is running (pgrep -f also matches shell scripts that merely
    mention o5-harness-rs in their command line, which made the server wait for a feeder that was not running)."""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            if open("/proc/%s/comm" % pid).read().strip() == "o5-harness-rs":
                return True
        except OSError:
            pass
    return False


def grab_jpeg(timeout=5.0):
    os.makedirs(SNAP_DIR, exist_ok=True)
    req, out = os.path.join(SNAP_DIR, "snap.req"), os.path.join(SNAP_DIR, "snap.jpg")
    if harness_running():
        t0 = time.time()
        with open(req, "w") as f:
            f.write(str(t0))
        while time.time() - t0 < timeout:
            if not os.path.exists(req) and os.path.exists(out) and os.path.getmtime(out) >= t0 - 0.05:
                return open(out, "rb").read(), "harness_feeder"
            time.sleep(0.05)
        try:
            os.remove(req)
        except OSError:
            pass
        raise RuntimeError("camera snapshot timed out - is device.cameraFeederPath set to feeder_camera_snap.py (run scripts/activate.sh)?")
    err = ""
    for attempt in range(3):          # the camera may be briefly held by another app: retry before giving up
        r = subprocess.run([sys.executable, os.path.join(HERE, "snap_once.py"), out], capture_output=True, text=True, timeout=30)
        if r.returncode == 0:
            return open(out, "rb").read(), "standalone"
        err = (r.stderr or r.stdout)[-300:]
        if "vi init failed" not in err and "init" not in err:
            break
        time.sleep(1.5)
    raise RuntimeError("standalone capture failed (camera busy? close other camera apps; if it persists reboot the board): " + err.strip().splitlines()[-1][:200] if err.strip() else "camera error")


def get_image(image_path):
    if image_path:
        return open(image_path, "rb").read(), "file"
    return grab_jpeg()


# ---------------------------------------------------------------- helpers
def parse_json(text):
    t = re.sub(r"^\s*```(?:json)?|```\s*$", "", text or "", flags=re.M)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None
    try:
        v = json.loads(m.group(0))
        return v if isinstance(v, dict) else None
    except ValueError:
        return None


def num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def where(x_pct):
    """x position (0 = left edge of the picture, 100 = right edge) -> clock face + side + turn hint."""
    x = num(x_pct)
    if x is None:
        return "position unclear", None
    x = max(0.0, min(100.0, x))
    if x < 15:
        side, clock = "far left", "10 o'clock"
    elif x < 38:
        side, clock = "left", "11 o'clock"
    elif x <= 62:
        side, clock = "straight ahead", "12 o'clock"
    elif x <= 85:
        side, clock = "right", "1 o'clock"
    else:
        side, clock = "far right", "2 o'clock"
    turn = int(round(abs(x - 50) / 50.0 * 35 / 5.0)) * 5  # degrees to turn to face it (approx, ~70 deg view)
    direction = None
    if turn >= 10:
        direction = "turn %s about %d degrees" % ("left" if x < 50 else "right", turn)
    return "%s (%s)" % (side, clock) if side != "straight ahead" else "straight ahead (12 o'clock)", direction


def dist_words(d):
    d = num(d)
    if d is None:
        return "distance unclear"
    if d < 0.8:
        return "within arm's reach"
    if d <= 7:
        return "about %d step%s away (~%.1f m)" % (max(1, round(d / STEP_M)), "" if round(d / STEP_M) == 1 else "s", d)
    return "far away (over 7 m)"


def height_words(h):
    k = str(h or "").lower().split(" ")[0]
    return {"floor": "on the floor", "low": "low down", "waist": "at table or waist height",
            "chest": "at chest height", "head": "at head height", "overhead": "overhead"}.get(k, "")


def quality_note(q):
    q = str(q or "good").lower()
    if q in ("good", "ok", ""):
        return None
    return {"dark": "The picture is too dark to be sure.", "blurry": "The picture is blurry (camera moving).",
            "blocked": "The camera view looks blocked or covered.", "glare": "Glare is hiding details."
            }.get(q, "Picture quality is poor (%s)." % q)


def level_rank(l):
    return {"stop": 3, "caution": 2, "info": 1}.get(str(l or "info").lower(), 1)


COMMON = ("The camera is held at chest height facing forward and the picture is what a blind person would see "
          "straight ahead. Describe positions by x_pct = horizontal position in the picture (0 = far left edge, 50 = "
          "straight ahead, 100 = far right edge), and distances in metres from the camera (estimate honestly; if "
          "unsure say so). Never invent things that are not visible. ")


def vlm(jpeg, prompt, max_tokens=800):
    return map_client.chat_image(jpeg, prompt, VLM_MODEL, max_tokens=max_tokens)


# ---------------------------------------------------------------- tool: describe
DESCRIBE_PROMPT = COMMON + """Return ONLY one JSON object:
{"image_quality": "good|dark|blurry|blocked|glare",
 "setting": "where this seems to be, <=12 words",
 "hazards": [{"what": "...", "x_pct": 0-100, "distance_m": number, "level": "stop|caution"}],
 "people": [{"doing": "...", "x_pct": 0-100, "distance_m": number}],
 "objects": [{"name": "...", "x_pct": 0-100, "distance_m": number}],
 "text_visible": true/false,
 "summary": "at most 40 words, calm spoken style, most important first",
 "answer": "direct answer to the user question below, or null"}
hazards = stairs, drops, steps, obstacles in the walking path, vehicles, wet floor, glass doors, hanging or low objects.
At most 4 hazards, 6 objects, 3 people, nearest first. User question: """


def tool_describe(question="", detail="short", image_path=None):
    set_status("working", "describe", "Looking...", question or "What is in front of me?")
    jpeg, src = get_image(image_path)
    t0 = time.time()
    raw = vlm(jpeg, DESCRIBE_PROMPT + (question or "(none - just describe the scene)"), 900)
    info = parse_json(raw)
    log("describe src=%s jpeg=%dB vlm=%.1fs" % (src, len(jpeg), time.time() - t0))
    if not info:
        text = "SCENE (unstructured): " + (raw or "").strip()[:900] + "\nSpeak it briefly, hazards first."
        return text, "Scene", text[:200], "info", {"raw": raw}
    lines, level, headline = [], "info", ""
    qn = quality_note(info.get("image_quality"))
    if qn:
        lines.append("PICTURE PROBLEM: " + qn + " Say so, and ask the user to hold still / improve light / lift the camera.")
        level = "caution"
    hz = [h for h in (info.get("hazards") or []) if isinstance(h, dict)]
    hz.sort(key=lambda h: (-level_rank(h.get("level")), num(h.get("distance_m"), 99)))
    for h in hz[:4]:
        pos, turn = where(h.get("x_pct"))
        lv = str(h.get("level") or "caution").upper()
        lines.append("%s: %s at %s, %s." % ("WARNING" if lv == "STOP" else "CAUTION", h.get("what"), pos, dist_words(h.get("distance_m"))))
        if level_rank(h.get("level")) > level_rank(level):
            level = str(h.get("level")).lower()
        if not headline:
            headline = "%s: %s %s" % (lv, h.get("what"), pos.split(" (")[0])
    if info.get("setting"):
        lines.append("SETTING: " + str(info["setting"]))
    if info.get("summary"):
        lines.append("SUMMARY: " + str(info["summary"]))
    if info.get("answer"):
        lines.append("ANSWER TO USER QUESTION: " + str(info["answer"]))
    ppl = [p for p in (info.get("people") or []) if isinstance(p, dict)]
    if ppl:
        lines.append("PEOPLE: " + "; ".join("%s at %s, %s" % (p.get("doing") or "person", where(p.get("x_pct"))[0], dist_words(p.get("distance_m"))) for p in ppl[:3]))
    objs = [o for o in (info.get("objects") or []) if isinstance(o, dict) and o.get("name")]
    if objs and detail == "full":
        lines.append("OBJECTS: " + "; ".join("%s at %s, %s" % (o["name"], where(o.get("x_pct"))[0], dist_words(o.get("distance_m"))) for o in objs[:6]))
    elif objs:
        lines.append("NEARBY (mention only if useful): " + ", ".join("%s %s" % (o["name"], where(o.get("x_pct"))[0].split(" (")[0]) for o in objs[:4]))
    if info.get("text_visible"):
        lines.append("There is readable text in view - offer to read it aloud.")
    lines.append("HOW TO SPEAK: warnings first, then at most three short sentences, clock-face directions, no filler. Offer 'repeat', 'read the text' or 'find something'.")
    if not headline:
        headline = (info.get("summary") or info.get("setting") or "Scene described")[:90]
    return "\n".join(lines), headline, str(info.get("summary") or ""), level, {"info": info, "raw": raw}


# ---------------------------------------------------------------- tool: read
OCR_PROMPT = "请识别并输出图片中的所有文字，保持原有排版。"
READ_PROMPT = """You help a blind person read printed text. The camera picture and OCR text (may contain errors) are given.
Return ONLY one JSON object:
{"kind": "street sign|menu|letter|label|screen|banknote|other|none",
 "text": "all legible text in natural reading order, corrected for obvious OCR errors, NOTHING invented; keep prices and numbers exactly",
 "key_points": ["at most 5 short points: names, prices, dates, deadlines, amounts, warnings"],
 "answer": "direct answer to the user question below or null",
 "partly_unreadable": true/false,
 "framing_advice": "how to re-aim for a better read (closer / flatter / more light / hold still / which edge is cut off) or null"}
If there is no text, kind = "none". User question / what to read: """


def clean_text(t):
    """Strip markdown the models add (##, **, tables) so the voice does not read symbols."""
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t or "")
    t = t.replace("**", "").replace("__", "")
    t = re.sub(r"(?m)^\s*[-*]\s+", "", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def tool_read(question="", kind="any", image_path=None):
    set_status("working", "read", "Reading...", question or "Reading the text in front of you")
    jpeg, src = get_image(image_path)
    t0 = time.time()
    ocr_text = ""
    if USE_OCR:
        try:
            ocr_text = map_client.chat_image(jpeg, OCR_PROMPT, OCR_MODEL, max_tokens=1500)
        except Exception as e:
            log("ocr failed:", e)
    t1 = time.time()
    raw = vlm(jpeg, READ_PROMPT + ("%s (expected: %s)" % (question or "read it all", kind or "any")) +
              "\nOCR text:\n" + (ocr_text or "(none)")[:3500], 1400)
    t2 = time.time()
    info = parse_json(raw)
    log("read src=%s jpeg=%dB ocr=%.1fs vlm=%.1fs ocr_chars=%d" % (src, len(jpeg), t1 - t0, t2 - t1, len(ocr_text or "")))
    if not info:
        info = {"kind": "other", "text": (ocr_text or raw or "").strip()}
    text = clean_text(str(info.get("text") or ""))
    if info.get("kind") in (None, "other", "unknown") and kind not in (None, "", "any"):
        info["kind"] = kind
    if not text and ocr_text and info.get("kind") != "none":
        text = clean_text(ocr_text)
    if not text or info.get("kind") == "none":
        adv = info.get("framing_advice") or "Move closer, hold the camera steady and flat to the page, and make sure there is light."
        msg = "NO READABLE TEXT FOUND. Tell the user, then advise: %s" % adv
        return msg, "No text found", adv, "caution", {"info": info, "ocr": ocr_text, "raw": raw}
    lines = ["TEXT TYPE: %s" % (info.get("kind") or "unknown")]
    truncated = len(text) > MAX_READ_CHARS
    lines.append("FULL TEXT (read it aloud in order; do not add words; read prices and numbers digit by digit if asked):\n" + text[:MAX_READ_CHARS] + (" ...[cut off - offer to read the rest after re-aiming]" if truncated else ""))
    kp = [str(k) for k in (info.get("key_points") or []) if k]
    if kp:
        lines.append("KEY POINTS: " + "; ".join(kp[:5]))
    if info.get("answer"):
        lines.append("ANSWER TO USER QUESTION: " + str(info["answer"]))
    if info.get("partly_unreadable"):
        lines.append("Some of it was unreadable: say so honestly. " + str(info.get("framing_advice") or ""))
    lines.append("HOW TO SPEAK: if the text is long, first say what it is and give the key points, then ask whether to read it all. For a short sign read it exactly. Say 'it says' - the reading can contain mistakes, so for money, medicine or legal documents tell the user to double-check with a person.")
    headline = (kp[0] if kp else text.replace("\n", " "))[:90]
    return "\n".join(lines), headline, text[:300].replace("\n", " "), "info", {"info": info, "ocr": ocr_text, "raw": raw}


# ---------------------------------------------------------------- tool: find
FIND_PROMPT = COMMON + """The user is looking for: "%s".
Return ONLY one JSON object:
{"image_quality": "good|dark|blurry|blocked|glare",
 "found": true/false,
 "matches": [{"description": "colour/shape/brand so the user can confirm it", "x_pct": 0-100, "distance_m": number,
              "level": "floor (on the ground)|low (below waist, e.g. shelf or under table)|waist (on a table, counter or desk top)|chest|head|overhead", "on_or_near": "what it sits on or next to", "confidence": "high|medium|low"}],
 "similar_but_not_it": ["things that might be confused with it"],
 "visible_nearby": ["up to 5 other objects visible, to help the user orient"],
 "advice_if_not_found": "where it might be / which way to pan the camera, or null"}
At most 3 matches, best first. If you are not sure it is the item, set confidence low. """


def tool_find(target="", image_path=None):
    target = (target or "").strip()
    if not target:
        return ("Ask the user what they want to find, then call this tool again with target set.", "What to find?", "", "info", {})
    set_status("working", "find", "Searching...", "for: " + target)
    jpeg, src = get_image(image_path)
    t0 = time.time()
    raw = vlm(jpeg, FIND_PROMPT % target.replace('"', "'"), 800)
    info = parse_json(raw)
    log("find src=%s jpeg=%dB vlm=%.1fs target=%r" % (src, len(jpeg), time.time() - t0, target))
    if not info:
        return ("Could not interpret the picture this time. Tell the user and ask them to pan slowly and try again.", "Try again", "", "caution", {"raw": raw})
    lines, level = [], "info"
    qn = quality_note(info.get("image_quality"))
    if qn:
        lines.append("PICTURE PROBLEM: " + qn)
    ms = [m for m in (info.get("matches") or []) if isinstance(m, dict)]
    if info.get("found") and ms:
        ms.sort(key=lambda m: (num(m.get("distance_m"), 99)))
        best = ms[0]
        pos, turn = where(best.get("x_pct"))
        hw = height_words(best.get("level"))
        head = "%s: %s, %s" % (target, pos.split(" (")[0], dist_words(best.get("distance_m")).split(" (")[0])
        lines.append("FOUND (%s confidence): %s - %s, %s%s%s." % (
            best.get("confidence") or "medium", best.get("description") or target, pos, dist_words(best.get("distance_m")),
            (", " + hw) if hw else "", (", " + str(best.get("on_or_near"))) if best.get("on_or_near") else ""))
        if turn:
            lines.append("GUIDANCE: %s, then walk toward it, reaching out slowly %s." % (turn, hw or "with your hand low and open"))
        else:
            lines.append("GUIDANCE: it is right ahead - walk forward slowly, hand out %s." % (hw or "low and open"))
        for m in ms[1:3]:
            lines.append("ALSO POSSIBLE: %s at %s, %s." % (m.get("description") or target, where(m.get("x_pct"))[0], dist_words(m.get("distance_m"))))
        if str(best.get("confidence")).lower() == "low":
            lines.append("Confidence is LOW: say it might be wrong and suggest confirming by touch.")
        sim = [str(s) for s in (info.get("similar_but_not_it") or []) if s]
        if sim:
            lines.append("Do not confuse with: " + ", ".join(sim[:3]))
        lines.append("Warn before reaching if a hot, sharp or fragile item is next to it. Offer to re-check as the user moves closer.")
        headline, sub = head, str(best.get("description") or "")
    else:
        adv = info.get("advice_if_not_found") or "Pan the camera slowly left, then right, and ask again."
        vis = [str(v) for v in (info.get("visible_nearby") or []) if v]
        lines.append("NOT FOUND in this view: %s." % target)
        lines.append("NEXT: %s" % adv)
        if vis:
            lines.append("What IS visible: " + ", ".join(vis[:5]))
        lines.append("HOW TO SPEAK: say it is not in view, tell the user to turn slowly about 45 degrees left or right (or tilt the camera down to the table) and ask again. Do not guess.")
        headline, sub, level = "%s: not in view" % target, adv, "caution"
    return "\n".join(lines), headline, sub, level, {"info": info, "raw": raw}


# ---------------------------------------------------------------- tool: check_path
PATH_PROMPT = COMMON + """Judge whether it is safe for a blind person to WALK STRAIGHT AHEAD from where the camera is.
Return ONLY one JSON object:
{"image_quality": "good|dark|blurry|blocked|glare",
 "path_clear": true/false,
 "clear_distance_m": number (how far ahead the floor looks clear and flat),
 "hazards": [{"what": "...", "kind": "step_down|stairs|drop|obstacle|vehicle|person|wet|glass|door|hanging|uneven|other",
              "x_pct": 0-100, "distance_m": number, "level": "stop|caution"}],
 "safer_direction": "straight|left|right|none",
 "confidence": "high|medium|low",
 "note": "<=25 words or null"}
Be conservative: unknown floor, shadows, glass, or anything you are unsure of counts as a hazard (caution). At most 5 hazards, nearest first."""


def tool_check_path(image_path=None):
    set_status("working", "check_path", "Checking path...", "")
    jpeg, src = get_image(image_path)
    t0 = time.time()
    raw = vlm(jpeg, PATH_PROMPT, 700)
    info = parse_json(raw)
    log("check_path src=%s jpeg=%dB vlm=%.1fs" % (src, len(jpeg), time.time() - t0))
    if not info:
        return ("UNSURE: the picture could not be analysed. Tell the user to STAY STILL and use their cane/guide, then try again.",
                "UNSURE - do not rely", "", "caution", {"raw": raw})
    hz = [h for h in (info.get("hazards") or []) if isinstance(h, dict)]
    hz.sort(key=lambda h: (-level_rank(h.get("level")), num(h.get("distance_m"), 99)))
    qn = quality_note(info.get("image_quality"))
    conf = str(info.get("confidence") or "medium").lower()
    stops = [h for h in hz if str(h.get("level")).lower() == "stop"]
    lines = []
    if stops or (info.get("path_clear") is False and hz and level_rank(hz[0].get("level")) >= 3):
        verdict, level = "STOP", "stop"
    elif qn or conf == "low":
        verdict, level = "UNSURE", "caution"
    elif hz or info.get("path_clear") is False:
        verdict, level = "CAUTION", "caution"
    else:
        verdict, level = "CLEAR", "info"
    if verdict == "STOP":
        lines.append("STOP. Tell the user to stop walking now.")
    elif verdict == "UNSURE":
        lines.append("UNSURE - do not rely on this check. " + (qn or "Confidence is low."))
    elif verdict == "CAUTION":
        lines.append("CAUTION - slow down.")
    else:
        d = num(info.get("clear_distance_m"))
        lines.append("PATH LOOKS CLEAR%s." % ((" for about %d steps (~%.1f m)" % (max(1, round(d / STEP_M)), d)) if d else ""))
    headline = verdict
    for h in hz[:5]:
        pos, turn = where(h.get("x_pct"))
        lines.append("%s: %s (%s) at %s, %s." % (str(h.get("level") or "caution").upper(), h.get("what"), str(h.get("kind") or "").replace("_", " "), pos, dist_words(h.get("distance_m"))))
    if hz:
        headline = "%s: %s %s" % (verdict, hz[0].get("what"), where(hz[0].get("x_pct"))[0].split(" (")[0])
    sd = str(info.get("safer_direction") or "").lower()
    # never point the user toward a side that has a hazard on it
    def hazard_on(side):
        for h in hz:
            x = num(h.get("x_pct"))
            if x is not None and ((side == "left" and x < 45) or (side == "right" and x > 55)) and num(h.get("distance_m"), 99) < 8:
                return True
        return False
    if verdict == "STOP":
        lines.append("Do not suggest a direction to walk. Tell the user to stand still, sweep with the cane, or ask a person nearby for help.")
    elif verdict == "CAUTION" and sd in ("left", "right") and not hazard_on(sd):
        lines.append("Possible safer way: bear slightly %s - the user must confirm with cane or touch." % sd)
    elif verdict in ("CAUTION", "UNSURE") and sd in ("none", "left", "right") and (sd == "none" or hazard_on(sd)):
        lines.append("No clearly safe direction seen: suggest slowing down, sweeping with the cane, or waiting for sighted help.")
    if info.get("note"):
        lines.append("NOTE: " + str(info["note"]))
    lines.append("ALWAYS END WITH: this is not a guarantee - keep using your cane or guide dog." if verdict in ("CLEAR", "CAUTION") else "Keep the user safe: stand still, wait for help if unsure.")
    return "\n".join(lines), headline, str(info.get("note") or ""), level, {"info": info, "raw": raw}


# ---------------------------------------------------------------- dispatch
def run_tool(name, fn, **kw):
    """Serialise camera+model work, remember the answer, update the status overlay."""
    with LOCK:
        try:
            text, headline, detail, level, dbg = fn(**kw)
        except Exception as e:
            log("tool error", name, repr(e))
            msg = ("Tool error: %s. Tell the user calmly that Seeing Eye could not see this time, to stay where they are if "
                   "unsure, and offer to try again." % e)
            set_status("error", name, "Could not see - try again", str(e)[:120], "caution")
            return msg
        LAST.update(text=text, at=time.time(), tool=name, headline=headline, detail=detail, level=level, dbg=dbg)
        set_status("done", name, headline, detail, level)
        return text


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, text):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        log("http", fmt % args)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, json.dumps({"ok": True, "credential": map_client.credential_mode(),
                                        "harness_running": harness_running(), "ocr_model": OCR_MODEL,
                                        "vlm_model": VLM_MODEL, "port": PORT}))
        elif self.path == "/status":
            try:
                self._send(200, open(STATUS_FILE, encoding="utf-8").read())
            except OSError:
                self._send(200, "{}")
        elif self.path == "/debug_last":
            with LOCK:
                self._send(200, json.dumps({k: LAST.get(k) for k in ("tool", "headline", "dbg")}, ensure_ascii=False, default=str))
        else:
            self._send(404, "not found")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            a = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if not isinstance(a, dict):
                a = {}
            img = a.get("debug_image_path")
            if self.path == "/describe":
                self._send(200, run_tool("describe", tool_describe, question=str(a.get("question") or ""), detail=str(a.get("detail") or "short"), image_path=img))
            elif self.path == "/read":
                self._send(200, run_tool("read", tool_read, question=str(a.get("question") or ""), kind=str(a.get("kind") or "any"), image_path=img))
            elif self.path == "/find":
                self._send(200, run_tool("find", tool_find, target=str(a.get("target") or ""), image_path=img))
            elif self.path == "/check_path":
                self._send(200, run_tool("check_path", tool_check_path, image_path=img))
            elif self.path == "/repeat":
                with LOCK:
                    t = LAST["text"]
                set_status("done", "repeat", LAST.get("headline") or "Nothing to repeat", LAST.get("detail") or "", LAST.get("level") or "info")
                self._send(200, (t + "\nThis is a repeat of the previous answer; say it again, more slowly and a little shorter.") if t else "Nothing has been described yet in this session. Offer to look.")
            else:
                self._send(404, "not found")
        except Exception as e:
            log("error", repr(e))
            self._send(200, "Tool error: %s. Tell the user calmly it did not work and offer to try again." % e)


if __name__ == "__main__":
    log("seeingeye on 127.0.0.1:%d credential=%s" % (PORT, map_client.credential_mode()))
    set_status("idle", "", "Seeing Eye ready", "Ask me what is in front of you", "info")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
