#!/usr/bin/env python3
"""Build / activate / restore the Seeing Eye CPM Harness profile. Run ON THE BOARD (scripts/activate.sh does this over SSH).

  seeingeye_profile.py build             write the profile to /root/seeingeye/o5_config.seeingeye.json (live config untouched)
  seeingeye_profile.py activate          back up the live /root/o5_config.json, then install the profile
  seeingeye_profile.py restore [--force] put the backup made by 'activate' back (refuses if someone else changed the config since)
  seeingeye_profile.py status            show which profile is live

Options for build/activate:
  --fallback-o45        use the MiniCPM-o-4.5-Realtime endpoint (protocol "4") for the realtime model instead of
                        minicpm-o5-realtime. Needed only while the board is not entitled to o5. UNTESTED.
  --realtime-model ID   any other realtime model id (default env SEEINGEYE_REALTIME_MODEL or minicpm-o5-realtime)
  --no-overlay          do not install the touchscreen overlay (device.displayFeederPath stays empty)

Follows docs/03: the profile starts from a fresh copy of the official config.example.json (never a partial file), keeps
foreground.protocolVersion "5" and omniMode "video" for o5, and adds the Seeing Eye persona, HTTP tools and camera
feeder. Harness must be stopped (exit it on the home screen) before activate/restore, otherwise it writes old
settings back on exit. No key is stored in the repo; if /root/seeingeye/seeingeye.env has MAP_API_KEY it is put into
foreground.apiKey of the profile on the board only (docs/03: a non-empty apiKey wins over the QR binding).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HARNESS = "/maixapp/modelbest/current/apps/map_omni_cam2"
CFG = os.environ.get("SEEINGEYE_CFG", "/root/o5_config.json")   # override only for dry-run tests
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = "/root/seeingeye"
PROFILE = os.path.join(STATE, "o5_config.seeingeye.json")
MARK = os.path.join(STATE, "active.json")
DEFAULT_MODEL = "minicpm-o5-realtime"
FALLBACK_MODEL = "MiniCPM-o-4.5-Realtime"


def harness_running():
    """True only if the Harness binary itself is running. (pgrep -f also matches shell scripts whose
    command line merely mentions o5-harness-rs, e.g. another project's queued dry-run script.)"""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            if open("/proc/%s/comm" % pid).read().strip() == "o5-harness-rs":
                return True
        except OSError:
            pass
    return False


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest() if os.path.exists(path) else None


def env_key():
    try:
        for line in open(os.path.join(STATE, "seeingeye.env"), encoding="utf-8"):
            if line.startswith("MAP_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


ENV_FILES = ["/root/medlabel/medlabel.env", "/root/gpioagent/gpioagent.env",
             "/root/seeingeye/seeingeye.env", "/root/tutor/tutor.env"]


def board_key():
    """Personal MAP key stored on the board by any project's set_key.sh (never in the repo)."""
    for env in ENV_FILES:
        try:
            for line in open(env, encoding="utf-8"):
                if line.startswith("MAP_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if k:
                        return k
        except OSError:
            pass
    return ""


def carry_key(path=CFG):
    """If the live config has an empty foreground.apiKey, fill it from the board-side env files."""
    try:
        c = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return
    fg = c.setdefault("foreground", {})
    if fg.get("apiKey"):
        return
    k = board_key()
    if not k:
        return
    fg["apiKey"] = k
    tmp = path + ".tmp"
    old = os.umask(0o077)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2)
    os.umask(old)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    print("carried the personal MAP key from the board env files into foreground.apiKey")


def build(opts):
    model = opts.get("model") or os.environ.get("SEEINGEYE_REALTIME_MODEL") or DEFAULT_MODEL
    if opts.get("fallback"):
        model = FALLBACK_MODEL
    cfg = json.load(open(os.path.join(HARNESS, "config.example.json"), encoding="utf-8"))
    tools = json.load(open(os.path.join(HERE, "harness_tools.json"), encoding="utf-8"))
    fg = cfg["foreground"]
    base = fg["endpoint"].split("?")[0]
    fg["endpoint"] = "%s?model=%s" % (base, model)
    fg["taskPrompt"] = tools["taskPrompt"]
    fg["mode"] = "omni"                       # the model also sees the camera
    fg["omniMode"] = "video"
    fg["protocolVersion"] = "4" if model != DEFAULT_MODEL and opts.get("fallback") else "5"
    fg["autoStartSession"] = os.environ.get("SEEINGEYE_AUTOSTART", "1") == "1"   # a blind user cannot tap Start
    fg["voice"] = os.environ.get("SEEINGEYE_VOICE", fg.get("voice"))
    k = env_key()
    if k:
        fg["apiKey"] = k
    cfg["audio"]["outputVolume"] = int(os.environ.get("SEEINGEYE_VOLUME", "60"))
    cfg["video"]["width"], cfg["video"]["height"] = 512, 384
    cfg["device"]["cameraFeederPath"] = os.path.join(HERE, "feeder_camera_snap.py")
    if not opts.get("no_overlay"):
        cfg["device"]["displayFeederPath"] = os.path.join(HERE, "feeder_display_overlay.py")
    cfg["tools"]["custom"]["http"] = tools["http"]
    os.makedirs(STATE, exist_ok=True)
    tmp = PROFILE + ".tmp"
    old = os.umask(0o077)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.umask(old)
    os.replace(tmp, PROFILE)
    print("profile written:", PROFILE, "(realtime model %s, protocol %s, %d tools)" % (model, fg["protocolVersion"], len(tools["http"])))


def activate(opts):
    if harness_running():
        sys.exit("O5 Harness is running - exit it on the home screen first (docs/03), then re-run.")
    build(opts)
    bak = None
    if os.path.exists(CFG):
        os.makedirs(os.path.join(STATE, "backup"), exist_ok=True)
        bak = os.path.join(STATE, "backup", "o5_config.pre-seeingeye-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(CFG, bak)
        os.chmod(bak, 0o600)
        print("backup of live config:", bak)
    shutil.copy2(PROFILE, CFG + ".tmp")
    os.chmod(CFG + ".tmp", 0o600)
    os.replace(CFG + ".tmp", CFG)
    json.dump({"backup": bak, "sha256": sha(CFG), "at": time.strftime("%Y-%m-%d %H:%M:%S")}, open(MARK, "w"))
    print("Seeing Eye is now the active Harness profile. Start O5 Harness from the home screen.")
    print("Undo: scripts/deactivate.sh (restores", bak or "no previous config - will just remove ours", ")")


def restore(opts):
    if harness_running():
        sys.exit("O5 Harness is running - exit it on the home screen first, then re-run.")
    if not os.path.exists(MARK):
        sys.exit("nothing to restore (Seeing Eye was not activated by this script)")
    mark = json.load(open(MARK))
    if sha(CFG) != mark.get("sha256") and not opts.get("force"):
        sys.exit("live /root/o5_config.json was changed after Seeing Eye was activated (another project?). Refusing to overwrite; use --force to restore anyway.")
    bak = mark.get("backup")
    if bak and os.path.exists(bak):
        shutil.copy2(bak, CFG)
        os.chmod(CFG, 0o600)
        print("restored", bak, "->", CFG)
        carry_key()
    else:
        if os.path.exists(CFG):
            os.remove(CFG)
        print("no earlier config existed: removed", CFG, "(Harness falls back to config.example.json)")
    os.remove(MARK)


def status(opts):
    live = sha(CFG)
    mark = json.load(open(MARK)) if os.path.exists(MARK) else None
    who = "Seeing Eye" if mark and mark.get("sha256") == live else "something else / default"
    print("live config:", CFG if live else "(none)", "-> profile:", who)
    if mark:
        print("activated at", mark.get("at"), "backup:", mark.get("backup"))
    print("built profile exists:", os.path.exists(PROFILE), "| harness running:", harness_running())


if __name__ == "__main__":
    a = sys.argv[1:]
    opts = {"fallback": "--fallback-o45" in a, "no_overlay": "--no-overlay" in a, "force": "--force" in a}
    if "--realtime-model" in a:
        opts["model"] = a[a.index("--realtime-model") + 1]
    cmd = next((x for x in a if x in ("build", "activate", "restore", "status")), None)
    {"build": build, "activate": activate, "restore": restore, "status": status}.get(cmd, lambda o: sys.exit(__doc__))(opts)
