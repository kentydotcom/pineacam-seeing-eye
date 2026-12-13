<p align="center"><img src="docs/img/hero.svg" alt="Seeing Eye 松果之眼 — a voice that sees for you" width="100%"></p>

# Seeing Eye · 松果之眼

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Hackathon](https://img.shields.io/badge/OpenBMB%20PineaCam-hackathon%2013%20Dec%202026-ffe94d?labelColor=0b0b10)
![Board](https://img.shields.io/badge/board-Sipeed%20MaixCAM2%20(AX630C)-6b5fd6)
![Models](https://img.shields.io/badge/models-MiniCPM--o%205%20%C2%B7%20MiniCPM--V%204.7%20%C2%B7%20MiniCPM--OCR-orange)
![Keys](https://img.shields.io/badge/API%20keys%20in%20repo-none-brightgreen)
![Status](https://img.shields.io/badge/live%20voice%20loop-waiting%20for%20o5%20access-f5b800)

> **A talking pair of eyes for blind and low-vision people.** Ask *"What's in front of me?"*, *"Read this menu"*, *"Is the path clear?"*, *"Find my keys"*. Hazards first. Clock-face directions. Distances in steps.

**Kent Lau**, solo entry. OpenBMB / ModelBest **PineaCam (松果CAM)** hackathon, 13 Dec 2026. [MIT License](LICENSE). **No API keys in this repo.**

**Landing page:** `site/` is deployed as `pineacam-seeing-eye-kl` on Fly.io, **live at <https://pineacam-seeing-eye-kl.fly.dev>** (see [Landing page (Fly.io)](#landing-page-flyio)).

| | |
|---|---|
| **Demo script** | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) (60–90 s shot list) and [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md) (tool-level demo while o5 is blocked) |
| **Landing page** | [site/](site/) (static, nginx on Fly.io) |
| **中文摘要** | [Jump to the Chinese summary](#中文摘要) |

---

## The problem and the idea

| Problem | What Seeing Eye does |
|---|---|
| A phone camera app makes a blind user aim, tap and read long captions. | Hands-free voice: the session starts by itself, you just talk. |
| Captions bury the one thing that can hurt you. | **Warnings are always spoken first**, then at most three short sentences. |
| "There is a chair" is not useful without where. | Clock face (12 = ahead, 3 = right, 9 = left) plus distance in steps. |
| Small text needs a sharp photo, but live video is low-res. | A camera feeder keeps a low-res stream for the voice model **and** saves a 1280×960 JPEG for OCR. |
| Over-confident AI is dangerous near traffic. | Conservative verdicts (STOP / CAUTION / UNSURE / CLEAR). It never says "safe". |

![What the touchscreen banner shows](docs/img/banner-states.svg)

Real rendered banners from the board's overlay code:

<table>
<tr>
<td width="50%"><img src="docs/img/overlay_stop.jpg" alt="Rendered STOP banner: stairs going down, left (11 o'clock), about 3 steps away"></td>
<td width="50%"><img src="docs/img/overlay_info.jpg" alt="Rendered result banner: keys left (11 o'clock), about 3 steps, English and Chinese"></td>
</tr>
</table>

## Features

| Say… | Tool | What happens |
|---|---|---|
| "What's in front of me?" "Where am I?" | `seeingeye_describe` | MiniCPM-V returns hazards, setting, people and objects with horizontal position and distance. The tool turns them into **warnings first**, then a short summary with clock directions ("keys at 11 o'clock, three steps"). |
| "Read this sign / menu / letter" | `seeingeye_read` | MiniCPM-OCR reads **all** the text; MiniCPM-V puts it in reading order, drops OCR noise, extracts key points (prices, dates, amounts) and answers the user's question. Long text: key points first, then "shall I read it all?". |
| "Is the way clear?" "Any steps?" | `seeingeye_check_path` | Conservative hazard check → **STOP / CAUTION / UNSURE / CLEAR**, hazards by clock direction and distance. Never points toward a side that has a hazard; says UNSURE on dark, blurry or blocked pictures. |
| "Find my keys / the white cup" | `seeingeye_find` | Clock direction, distance in steps, height (table / floor / shelf), degrees to turn, reach hint; if not in view, which way to pan the camera. |
| "Say that again" | `seeingeye_repeat` | Repeats the last answer. No new photo. |

Spoken style (set in the Harness `taskPrompt`): hazards first, short sentences, answers in the user's language (English / Mandarin / Cantonese), never invents text or objects, reminds the user it does **not** replace a cane or guide dog, suggests emergency numbers if the user sounds in danger.

```mermaid
mindmap
  root((Seeing Eye))
    Voice in
      What's in front of me
      Read this menu
      Is the path clear
      Find my keys
      Say that again
    Tools on port 8791
      describe
      read
      check_path
      find
      repeat
    Safety
      hazards first
      never says safe
      UNSURE when dark
      cane reminder
    Output
      speech
      big banner
      English and Chinese
```

---

## System architecture

![System architecture](docs/img/architecture.svg)

The same thing as a diagram GitHub can zoom and copy:

```mermaid
flowchart LR
  subgraph BOARD["PineaCam = Sipeed MaixCAM2 (AX630C, Ubuntu 22.04, MaixPy 4.12.6)"]
    MIC["🎙 Microphones"]
    CAM["📷 Camera 1280x960"]
    SPK["🔊 Speaker"]
    LCD["🖥 Touchscreen banner"]
    H["CPM/O5 Harness 1.1.7<br/>voice agent + function calling"]
    S["seeingeye_server.py :8791<br/>stdlib HTTP, 127.0.0.1 only"]
    F["feeder_camera_snap.py<br/>owns the sensor<br/>512x384 stream + hi-res JPEG"]
    O["feeder_display_overlay.py<br/>red / amber / yellow banner"]
    NPU["AX630C NPU<br/>(free for on-chip YOLO / OCR extensions)"]
  end
  subgraph MAP["ModelBest MAP cloud"]
    O5["minicpm-o5-realtime<br/>WSS /v1/realtime"]
    V["MiniCPM-V-4.7-35B-A3B"]
    OCR["MiniCPM-OCR-1.0"]
  end
  MIC --> H
  CAM --> F
  F -->|"low-res stream"| H
  H <-->|"WSS audio + video"| O5
  H -->|"HTTP tool call"| S
  S -->|"snapshot request"| F
  S -->|"HTTPS"| V
  S -->|"HTTPS"| OCR
  S -->|"status.json"| O
  O --> LCD
  H -->|"speech"| SPK
```

### "What's in front of me?" step by step

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant H as CPM/O5 Harness (board)
  participant O5 as minicpm-o5-realtime (MAP)
  participant S as Tool server :8791
  participant F as Camera feeder
  participant V as MiniCPM-V-4.7-35B-A3B (MAP)
  participant D as Touchscreen overlay
  U->>H: "What's in front of me?"
  H->>O5: audio + low-res video (WSS)
  O5-->>H: function call seeingeye_describe
  H-->>U: "Looking."
  H->>S: POST /describe
  S->>F: request one 1280x960 JPEG
  F-->>S: sharp JPEG
  S->>V: image + structured prompt
  V-->>S: hazards, setting, objects (position, distance)
  S->>S: warnings first, clock face, steps, max 3 sentences
  S-->>D: status.json (banner text + level)
  S-->>H: speakable answer
  H->>O5: tool result
  O5-->>H: speech audio
  H-->>U: "Careful: chair at 2 o'clock, two steps. Keys at 11 o'clock..."
  Note over D: banner fades after 25 s
```

### How a path check decides

```mermaid
stateDiagram-v2
  [*] --> Listening
  Listening --> Capturing: "Is the path clear?"
  Capturing --> Unsure: photo dark / blurry / blocked
  Capturing --> Analysing: sharp photo
  Analysing --> Stop: hazard in the way (stairs, drop, obstacle)
  Analysing --> Caution: hazard beside the path
  Analysing --> Unsure: low confidence
  Analysing --> Clear: nothing found
  Stop --> Speaking: red banner, never says which way to walk
  Caution --> Speaking: amber banner, bear away from hazard
  Unsure --> Speaking: amber banner, how to re-aim
  Clear --> Speaking: "looks clear" + keep your cane
  Speaking --> Listening: banner fades after 25 s
  Listening --> Repeating: "Say that again"
  Repeating --> Speaking: last answer, no new photo
```

### Deployment topology

```mermaid
flowchart TB
  subgraph LAPTOP["Developer laptop"]
    SCRIPTS["scripts/deploy.sh<br/>activate.sh · status.sh · test_tool.sh"]
  end
  subgraph WIFI["Same Wi-Fi network"]
    subgraph PINEA["PineaCam (MaixCAM2)"]
      SYS["systemd: seeingeye.service<br/>MemoryMax 80M"]
      HARN["O5 Harness<br/>/root/o5_config.json (backed up first)"]
      ENV["/root/seeingeye/seeingeye.env<br/>(chmod 600, key stays here)"]
    end
  end
  subgraph CLOUD["Internet"]
    MAPC["ModelBest MAP API"]
    FLY["Fly.io: static landing page<br/>pineacam-seeing-eye-kl"]
  end
  SCRIPTS -- "ssh / scp" --> PINEA
  PINEA -- "HTTPS + WSS (images, audio)" --> MAPC
  FLY -. "links to" .-> GH["GitHub repo"]
```

---

## Hardware

| Part | Detail |
|---|---|
| **PineaCam 松果CAM** | = **Sipeed MaixCAM2**, **AX630C** SoC (on-chip NPU), 447 MB RAM, Ubuntu 22.04, MaixPy 4.12.6, Python 3.13 |
| Camera | Opened at **1280×960**; downscaled to 512×384 for the realtime model, full-size JPEG saved on request |
| Microphones + speaker | 2 microphones and a speaker for the voice loop; volume defaults to 60 |
| Touchscreen | 2.4", draws the large high-contrast banner (≥40 px type) |
| Network | Wi-Fi 6. Pictures leave the board only when a tool is used |
| Extras | None. No ToF or thermal module is attached (not needed) |

## Models used (exactly as named in the code)

| Model id | API | Use |
|---|---|---|
| `minicpm-o5-realtime` (MiniCPM-o 5) | WSS `/v1/realtime` | foreground real-time voice + video agent, thinking, function calling (CPM Harness, `protocolVersion "5"`, `omniMode "video"`) |
| `MiniCPM-V-4.7-35B-A3B` | `/v1/chat/completions` | scene description, hazards, object finding with position and distance, text structuring |
| `MiniCPM-OCR-1.0` | `/v1/chat/completions` | full-page text recognition for signs, menus, letters |
| *(fallback, not working today)* `MiniCPM-o-4.5-Realtime` | WSS | optional realtime model if the account has no o5 access |

Defaults can be overridden with `SEEINGEYE_VLM_MODEL` and `SEEINGEYE_OCR_MODEL` in the env file. None of the models run on the board; the AX630C NPU is left free.

---

## Run it

Prerequisites: PineaCam on Wi-Fi, board bound on the [ModelBest platform](https://platform.modelbest.cn/) (scan the QR in a preinstalled app) **or** your own MAP API key, and a computer on the same network with SSH access to the board (default `root` / `sipeed`; set up an SSH key).

```bash
export BOARD=<board-ip>  SSH_OPTS="-i ~/.ssh/pineacam"          # your board address and key

./scripts/deploy.sh                    # copy files to /root/seeingeye, start the tool server (systemd, port 8791)
./scripts/test_tool.sh tests/samples   # try all tools on sample pictures (menu, street sign, cluttered desk, hazards)
./scripts/test_tool.sh                 # or on whatever the camera sees right now (Harness stopped)

# optional: put YOUR personal MAP key on the board only (hidden input; never in the repo)
./scripts/set_key.sh

# make Seeing Eye the live voice agent (backs up the current config; exit O5 Harness on the board first)
./scripts/activate.sh
#   ./scripts/activate.sh --fallback-o45          # MiniCPM-o-4.5-Realtime: not usable on 13 Dec 2026, see Status
#   ./scripts/activate.sh --realtime-model <id>   # any other realtime model id
# then open O5 Harness on the board's home screen: the session starts automatically.
# Say "What's in front of me?"

./scripts/status.sh                    # which profile is live, is the tool server up
./scripts/deactivate.sh                # put the previous Harness config back (refuses if another project changed it since)
```

**Env file** (on the board: `/root/seeingeye/seeingeye.env`, `chmod 600`; template: [board/seeingeye.env.example](board/seeingeye.env.example)):

```ini
# Personal MAP API key from https://platform.modelbest.cn/ -> API Keys. NEVER commit the real file.
MAP_API_KEY=<your-map-api-key>
# If MAP_API_KEY is empty, fall back to the board's QR binding credential (1 = allow, 0 = refuse)
SEEINGEYE_ALLOW_DEVICE_BINDING=1
#SEEINGEYE_PORT=8791
#SEEINGEYE_VLM_MODEL=MiniCPM-V-4.7-35B-A3B
#SEEINGEYE_OCR_MODEL=MiniCPM-OCR-1.0
#SEEINGEYE_USE_OCR=1
#SEEINGEYE_MAX_READ_CHARS=1800
#SEEINGEYE_CAP_W=1280
#SEEINGEYE_CAP_H=960
```

`activate.sh` builds the profile from the official `config.example.json`, keeps `protocolVersion "5"` and `omniMode "video"`, adds the persona, the 5 HTTP tools, the camera feeder and the display overlay, and only touches `/root/o5_config.json` after backing it up to `/root/seeingeye/backup/`. The tool server itself never touches that file.

Try a tool by hand on the board:

```bash
curl -s -X POST http://127.0.0.1:8791/find -d '{"target":"my keys"}'
curl -s http://127.0.0.1:8791/health
```

### Demo

* Shot list: [DEMO_SCRIPT.md](DEMO_SCRIPT.md). Fallback while o5 is blocked: [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md).
* Sample output from the real board is written by `test_tool.sh` to `tests/sample_run_output.txt` (git-ignored).

<table>
<tr>
<td width="33%"><img src="docs/img/samples/menu.jpg" alt="Sample menu picture"><br><sub>menu → <code>seeingeye_read</code>: "Wonton Noodles (6 pcs) HK$58"</sub></td>
<td width="33%"><img src="docs/img/samples/sign.jpg" alt="Sample street sign picture"><br><sub>sign → "MAIN STREET, NO PARKING 8AM-6PM MON-FRI"</sub></td>
<td width="33%"><img src="docs/img/samples/desk.jpg" alt="Sample desk picture"><br><sub>desk → <code>seeingeye_find</code>: keys at 11 o'clock, ~1 step</sub></td>
</tr>
</table>

Sample pictures are test images, **not** frames captured by the board's camera.

---

## o5 access status (13 Dec 2026)

```mermaid
flowchart LR
  A["Harness connects to<br/>minicpm-o5-realtime"] --> B{"Key has o5 access?"}
  B -- "no today: 404 model_not_found" --> C["Tool-level demo<br/>curl / test_tool.sh drive the same 5 tools<br/>real camera + real MAP models"]
  B -- "yes (after organisers enable it)" --> D["Full voice demo<br/>no code change needed"]
  A -.-> E["MiniCPM-o-4.5-Realtime<br/>handshake 101, then backend_error"]
```

* `minicpm-o5-realtime` returns **`404 model_not_found`** for our key and binding today (Harness log: `连接失败: HTTP error: 404 Not Found`). The organisers have been notified. No code change is needed once access is enabled.
* The docs say the Harness foreground officially supports MiniCPM-o 5 only. The `MiniCPM-o-4.5-Realtime` profile (`--fallback-o45`) connects (HTTP 101) but the server closes the session with a backend error, so it is **not** a working voice fallback.
* **Fallback that works now:** call the same tools with `curl` / `scripts/test_tool.sh` on the board. The camera, MiniCPM-V and MiniCPM-OCR are all real; only the voice front end is missing. See [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md).

## Accessibility and safety

* **Hands-free:** the voice session auto-starts; everything is voice in and out.
* **Low vision:** touchscreen banner with ≥40 px type, red for STOP, amber for CAUTION / UNSURE, yellow on black otherwise; fades after 25 s.
* **Safety first:** warnings are always spoken before anything else; the path check is conservative and says UNSURE rather than guessing. With a STOP hazard it will not tell the user which way to walk.
* **Privacy:** pictures are sent to the MAP API only when a tool is used; only the last JPEG is kept, in `/tmp` on the board. The tool server listens on 127.0.0.1 only. No keys in the repo.

## ⚠️ Limitations and disclaimer (honest)

* **Not a mobility aid and not a medical device.** It can miss glass, wires, kerbs and fast-moving things. Keep your cane or guide dog. Do **not** rely on it to cross roads. For money, medicine or legal papers, double-check text with a person.
* **Live voice flow is blocked today** (o5 404, above). Tested on a real MaixCAM2: tool server, all five tools against MAP (MiniCPM-OCR + MiniCPM-V) with sample pictures and one real camera frame, profile build, touchscreen banner rendering. Dry run on 13 Dec 2026: activation, key and live "describe" from the real camera passed; find / read / check_path worked on sample pictures and one glare-heavy live frame (avoid bright lights behind the scene).
* Distances and clock directions are estimates from one 2-D picture (about 70° field of view): guidance, not measurement.
* The AX630C camera can only be opened by one program. The standalone fallback fails while the home screen or another app holds it; use the Harness path (the default). If a capture says `vi init failed` and nothing else runs, reboot the board.
* Each tool call needs the network and takes about 3–8 s (cloud round trip). No on-device fallback model is wired in yet.
* `tests/samples/sidewalk_hazards.jpg` contains one small, distant pedestrian; the other sample pictures contain no people. This README shows no photos of faces.

## Repo layout

```
board/    seeingeye_server.py   tool server (stdlib)           feeder_camera_snap.py       camera feeder with hi-res snapshot hook
          map_client.py         MAP API client                 feeder_display_overlay.py   touchscreen banner feeder
          seeingeye_profile.py  build / activate / restore     harness_tools.json          persona + 5 tool definitions
          snap_once.py          standalone capture             seeingeye.service / seeingeye.env.example
scripts/  deploy.sh  activate.sh  deactivate.sh  status.sh  set_key.sh  test_tool.sh
tests/    samples/ (menu, street sign, cluttered desk, sidewalk hazards)
docs/     img/ (hero, architecture, banner-states, rendered banners, sample thumbnails)
site/     index.html  Dockerfile  nginx.conf  fly.toml        (Fly.io landing page)
```

## Landing page (Fly.io)

`site/` is a single static page served by nginx (256 MB shared-cpu machine, auto-stop, region `sin`; Fly.io no longer provisions new machines in `hkg`).

**Live:** <https://pineacam-seeing-eye-kl.fly.dev>

```bash
cd site && fly apps create pineacam-seeing-eye-kl   # first time only
fly deploy --app pineacam-seeing-eye-kl
```

## Credits

* **Kent Lau**: idea, code, board work, solo entry.
* [OpenBMB](https://github.com/OpenBMB) / ModelBest: MiniCPM-o 5, MiniCPM-V, MiniCPM-OCR, the MAP platform and the CPM/O5 Harness; the PineaCam hackathon organisers and [pineacam-docs](https://github.com/TheNight-Watch/pineacam-docs).
* [Sipeed](https://sipeed.com/): MaixCAM2 hardware and MaixPy.
* Sample pictures in `tests/samples` are test pictures for demonstration.

## License

MIT (see [LICENSE](LICENSE)).

---

## 中文摘要

**松果之眼（Seeing Eye）** 是为盲人和低视力人群做的语音"眼睛"，运行在 OpenBMB 松果CAM（Sipeed MaixCAM2，AX630C）上。直接开口问："我面前有什么？"、"帮我读一下菜单"、"前面路通吗？"、"帮我找钥匙"。

* **怎么工作：** CPM/O5 Harness 听你说话，调用板上 8791 端口的 5 个工具；工具让相机拍一张 1280×960 的清晰照片，再请 MAP 云上的 **MiniCPM-V-4.7-35B-A3B** 和 **MiniCPM-OCR-1.0** 分析。回答**先说危险**，再用钟表方位（12 点＝正前方）和步数描述，同时在触摸屏上用红色（STOP）、琥珀色（CAUTION / UNSURE）或黄底黑字显示大字横幅（中英双语）。
* **安全：** 路况检查非常保守，只会说"看起来通畅"，**绝不说"安全"**；提醒用户继续使用盲杖或导盲犬。
* **当前状态（2026-12-13）：** 实时语音模型 `minicpm-o5-realtime` 对我们的 Key 返回 `404 model_not_found`，已通知主办方；开通后无需改代码。目前用 `curl` / `scripts/test_tool.sh` 在真机上演示同样的 5 个工具（真实相机 + 真实云端模型）。
* **运行：** 见上方 [Run it](#run-it)；Key 只放在板子的 `seeingeye.env`，仓库里不含任何 Key。
* **免责声明：** 本作品不是行动辅助设备，也不是医疗器械，可能漏掉玻璃、电线、路缘等；请勿用于过马路；金额、药品、法律文件请找人复核。
