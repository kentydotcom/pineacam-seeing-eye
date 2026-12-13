# Seeing Eye — 60–90 s demo video shot list

The hackathon docs do not set a video length; 60–90 s is a good target. Record on the **real PineaCam** (phone filming the board and
the scene, including the touchscreen). Quiet room, volume ~60 %. Angle the camera away from bright lights (a live frame in the dry run
was overexposed).
Props: a menu (or any printed page), a street-sign printout, a table with keys + mug + phone, a chair or box on the floor.

**Runnable today?** "Now" = can be filmed today at tool level without MiniCPM-o 5 (call the tools with `curl` /
`scripts/test_tool.sh`, see [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md)). "o5" = needs the live voice session, blocked while
`minicpm-o5-realtime` returns `404 model_not_found`.

| t | Shot | Say (user) | Expect (agent / screen) | Today |
|---|---|---|---|---|
| 0:00–0:08 | Title card + wide shot: person holding the board at chest height. Caption: *"Seeing Eye — a voice that sees for you"* | — | — | Now |
| 0:08–0:22 | Table with keys, mug, phone | "What's in front of me?" | Describes the table with clock directions (`describe`) | Now (curl, live camera) / o5 (voice) |
| 0:22–0:36 | Same table | "Find my keys." | "Keys at 11 o'clock… turn left about 25 degrees…" (`find`) | Now (curl) / o5 (voice) |
| 0:36–0:52 | Hold up the menu | "Read this menu." then "How much is the wonton noodles?" | Menu text read by MiniCPM-OCR, price answered (`read`) | Now (curl) / o5 (voice) |
| 0:52–1:06 | Street-sign printout | "What does this sign say?" | "It says Main Street… No parking 8 AM to 6 PM Monday to Friday." | Now (curl) / o5 (voice) |
| 1:06–1:22 | Point at a chair/box on the floor | "Is the path clear?" | **STOP** + warning first (`check_path`) | Now (curl) / o5 (voice) |
| 1:22–1:30 | Wide shot | "Say that again." | Repeats (`repeat`). End card: *Seeing Eye · MiniCPM-o 5 + MiniCPM-V-4.7-35B-A3B + MiniCPM-OCR-1.0 on PineaCam* + repo link | Now (curl) / o5 (voice) |

Tips
* One request at a time; each tool takes ≈ 5–8 s.
* Show the red STOP result at least once — it is the visual hook.
* Second language: ask "我面前有什么？" — answers come back in the user's language.
* **Before recording (voice version):** `./scripts/deploy.sh`, `./scripts/activate.sh`, open O5 Harness, say "Hello" and confirm `session.created`.
