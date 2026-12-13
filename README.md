# Seeing Eye · 松果之眼

**A talking pair of eyes for blind and low-vision people, built on the OpenBMB PineaCam (松果CAM).**
Ask out loud: *"What's in front of me?"*, *"Read this menu"*, *"Is the path clear?"*, *"Find my keys"*. A real-time voice agent
(MiniCPM-o 5 on CPM Harness) watches the camera, and five custom tools take a **sharp full-size photo** and ask MiniCPM-OCR and
MiniCPM-V on the MAP platform for the details. The answer is spoken safety-first, with clock-face directions and distances in steps,
and shown in huge high-contrast type on the board's touchscreen for low-vision users and bystanders.

> Hackathon entry for the PineaCam / OpenBMB hackathon. Submission = real-device demo video (see [DEMO_SCRIPT.md](DEMO_SCRIPT.md)) + this repo. **No API keys are in this repo.**

## What it does

| Say… | Tool | What happens |
|---|---|---|
| "What's in front of me?" "Where am I?" | `seeingeye_describe` | MiniCPM-V returns hazards, setting, people and objects with horizontal position and distance. The tool turns them into **warnings first**, then a short summary with clock directions ("keys at 11 o'clock, three steps"). |
| "Read this sign / menu / letter" | `seeingeye_read` | MiniCPM-OCR reads **all** the text, MiniCPM-V puts it in reading order, drops OCR noise, extracts key points (prices, dates, amounts) and answers the user's question about it. Long text: key points first, then "shall I read it all?". |
| "Is the way clear?" "Any steps?" | `seeingeye_check_path` | Conservative hazard check → **STOP / CAUTION / UNSURE / CLEAR**, hazards by clock direction and distance. It never says "safe", never points toward a side that has a hazard, and says UNSURE on dark/blurry/blocked pictures. |
| "Find my keys / the white cup" | `seeingeye_find` | Locates the object, gives clock direction, distance in steps, height (table / floor / shelf), how many degrees to turn and a reach hint; if not in view, says which way to pan the camera. |
| "Say that again" | `seeingeye_repeat` | Repeats the last answer, no new photo. |

Spoken style (set in the Harness `taskPrompt`): hazards first, short sentences, clock face (12 = straight ahead), distances in steps,
always answers in the user's language (English / Mandarin / Cantonese), never invents text or objects, reminds that it does **not**
replace a cane or guide dog, and suggests emergency numbers if the user sounds in danger.

## Models and hardware used

**Hardware:** Sipeed MaixCAM2 (PineaCam / 松果CAM) — AX630C SoC, camera, 2.4" touchscreen (banner), 2 microphones + speaker (voice), Wi-Fi 6.
No extra peripherals needed. Ubuntu 22.04, MaixPy 4.12.6, CPM Harness 1.1.7.

**Models (all via the ModelBest MAP platform, none run on the board):**

| Model | Use |
|---|---|
| `minicpm-o5-realtime` (MiniCPM-o 5, WSS /v1/realtime) | foreground real-time voice + video agent, thinking, function calling (CPM Harness) |
| `MiniCPM-V-4.7-35B-A3B` (/v1/chat/completions) | scene description, hazards, object finding with position/distance, text structuring |
| `MiniCPM-OCR-1.0` (/v1/chat/completions) | full-page text recognition for signs, menus, letters |
| *(fallback)* `MiniCPM-o-4.5-Realtime` | optional realtime model if the account has no o5 access — see below |

## How it works

```
 mic ──► CPM Harness (MiniCPM-o 5, sees low-res video) ──► speaker
              │  calls HTTP tools (127.0.0.1:8791)
              ▼
   seeingeye_server.py (stdlib, ~26 MB RAM)
     1. asks the camera feeder for ONE 1280x960 JPEG   ◄── feeder_camera_snap.py (owns the camera, streams 512x384 to Harness)
     2. MiniCPM-OCR / MiniCPM-V on MAP (≈ 3–5 s each)
     3. composes a safety-first, speakable answer; writes /tmp/seeingeye/status.json
              │
              ▼
   feeder_display_overlay.py draws a big red / amber / black-and-yellow banner on the touchscreen (English + 中文)
```

Only one program may open the camera, so the Harness keeps it through our own camera feeder (`device.cameraFeederPath`), which
opens the sensor at 1280x960, streams a downscaled 512x384 to the realtime model and saves a full-resolution JPEG on request — sharp
photos for OCR without a second camera user. With the Harness stopped, the tool server falls back to a standalone capture.

## Run it

Prerequisites: PineaCam on Wi-Fi, board bound on the [ModelBest platform](https://platform.modelbest.cn/) (scan the QR in a preinstalled
app) or your own MAP API key, a computer on the same network with SSH access to the board (default `root` / `sipeed`; set up an SSH key).

```bash
export BOARD=<board-ip>  SSH_OPTS="-i ~/.ssh/pineacam"          # your board address and key

./scripts/deploy.sh                 # copy files to /root/seeingeye, start the tool server (systemd, port 8791)
./scripts/test_tool.sh tests/samples   # try all tools on sample pictures (menu, street sign, cluttered desk, hazards)
./scripts/test_tool.sh              # or on whatever the camera sees right now (Harness stopped)

# optional: put YOUR personal MAP key on the board only (hidden input; never in the repo)
./scripts/set_key.sh

# make Seeing Eye the live voice agent (backs up the current config; exit O5 Harness on the board first)
./scripts/activate.sh
#   ./scripts/activate.sh --fallback-o45     # MiniCPM-o-4.5-Realtime (protocol 4) - not usable on 13 Dec 2026, see Status
#   ./scripts/activate.sh --realtime-model <id>   # any other realtime model id
# then open O5 Harness on the board's home screen — the session starts automatically (blind users can't tap "Start"). Say "What's in front of me?"

./scripts/status.sh                 # which profile is live, is the tool server up
./scripts/deactivate.sh             # put the previous Harness config back (refuses if another project changed it since)
```

`activate.sh` follows docs/03: it builds the profile from the official `config.example.json` (not a partial file), keeps
`protocolVersion "5"` and `omniMode "video"`, adds the persona, the 5 HTTP tools, the camera feeder and the display overlay, and
only touches `/root/o5_config.json` after backing it up to `/root/seeingeye/backup/`. The tool server never touches that file.

Tool server settings live in `/root/seeingeye/seeingeye.env` on the board (template: `board/seeingeye.env.example`): models, port, capture size.
Tool calls can also be made by hand, e.g. `curl -s -X POST http://127.0.0.1:8791/find -d '{"target":"my keys"}'` on the board.

## Accessibility and safety notes

* **Hands-free:** auto-starts the voice session; everything is voice in/out. Volume defaults to 60 (set `SEEINGEYE_VOLUME`).
* **Low vision:** touchscreen banner with ≥40 px type, red for STOP, amber for CAUTION/UNSURE, yellow-on-black otherwise; fades after 25 s.
* **Safety first:** warnings are always spoken before anything else; the path check is deliberately conservative and reports UNSURE rather than guessing.
  It will not tell the user which way to walk when there is a STOP hazard.
* **Not a mobility aid:** the camera can miss glass, wires, kerbs, fast-moving things. The agent says so and tells the user to keep their cane or guide dog.
* **Honest uncertainty:** low confidence, poor light and cut-off text are reported plainly with how to re-aim; text is read as "it says…" with a double-check reminder for money, medicine and legal papers.
* **Privacy:** pictures are sent to the MAP API only when a tool is used; nothing is stored except the last JPEG in `/tmp` on the board. The tool server listens on 127.0.0.1 only.

## Repo layout

```
board/    seeingeye_server.py   tool server (stdlib)        feeder_camera_snap.py   camera feeder with hi-res snapshot hook
          map_client.py         MAP API client              feeder_display_overlay.py   touchscreen banner feeder
          seeingeye_profile.py  build/activate/restore      harness_tools.json      persona + 5 tool definitions
          snap_once.py          standalone capture          seeingeye.service / seeingeye.env.example
scripts/  deploy.sh  activate.sh  deactivate.sh  status.sh  set_key.sh  test_tool.sh
tests/    samples/ (menu, street sign, cluttered desk, sidewalk hazards)   sample_run_output.txt
docs/     overlay_*.jpg (rendered banner examples)
```

## Status / limitations (honest)

* Tested on a real MaixCAM2: tool server, all five tools against MAP (MiniCPM-OCR + MiniCPM-V) with sample pictures and one real camera frame, profile build, touchscreen banner rendering.
* Live **voice** flow end-to-end is **blocked today**: `minicpm-o5-realtime` returns `404 model_not_found` for this key / binding
  (Harness log: `连接失败: HTTP error: 404 Not Found`). The organisers have been notified. No code change is needed once o5 access
  is enabled. Dry run on 13 Dec 2026: activation, key and live "describe" from the real camera passed; find / read / check_path
  worked on sample pictures and one glare-heavy live frame (avoid bright lights behind the scene when filming).
* The AX630C camera can only be opened by one program; the standalone fallback fails while the home screen (or another app) holds it — use the Harness path (the default for the demo). If a capture says `vi init failed` and nothing else runs, reboot the board.
* Distances and clock directions are estimates from one 2-D picture (≈70° field of view) — good for guidance, not measurement.
* The `--fallback-o45` profile (`activate.sh --fallback-o45`, MiniCPM-o-4.5-Realtime) is not a working voice fallback: the docs say
  the Harness foreground officially supports MiniCPM-o 5 only, and on 13 Dec 2026 the o4.5 realtime session was closed by the
  server with a backend error.
* Until o5 works, a real-device demo can be filmed at tool level: see [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md).

## Test images

`tests/samples/*.jpg` (menu, street sign, cluttered desk, sidewalk hazards) are sample pictures used for testing, not frames captured
by the board's camera; `docs/overlay_*.jpg` are rendered banners. `sidewalk_hazards.jpg` shows one small, distant pedestrian.

## Team / author

Kent Lau (solo) - OpenBMB / ModelBest PineaCam (松果CAM) hackathon, 13 Dec 2026.

## License

MIT (see LICENSE).
