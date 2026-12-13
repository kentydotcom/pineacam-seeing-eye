# Seeing Eye — 60–90 s demo video shot list

Record on the **real PineaCam** (phone filming the board and the room; screen-record not possible, so film the touchscreen). Quiet room, volume ~60%.
Props: a menu (or any printed page), a street-sign printout, a table with keys + mug + phone, a chair or box on the floor, three steps / a doorstep if available.

**Before recording:** `./scripts/deploy.sh`, `./scripts/activate.sh`, open O5 Harness, say "Hello" and confirm `session.created`. Keep the board on a lanyard/held at chest height. Do a dry run — each tool takes ≈ 5–8 s, so say "Looking" lines are covered by the agent.

| t | Shot | Say (user) | Expect (agent / screen) |
|---|---|---|---|
| 0:00–0:08 | Title card + wide shot: person holding the board at chest height, eyes closed or blindfold. Caption: *"Seeing Eye — a voice that sees for you"* | — | — |
| 0:08–0:22 | Table with keys, mug, phone | "What's in front of me?" | Describes the table with clock directions. Cut to the touchscreen banner (yellow on black). |
| 0:22–0:36 | Same table | "Find my keys." | "Keys at 11 o'clock, within reach… turn left about 25 degrees…" Move the board toward them; "Find my keys" again → closer. Banner shows *Keys: left (11 o'clock)…* |
| 0:36–0:52 | Hold up the menu | "Read this menu." then "How much is the wonton noodles?" | Key points then full text; answers the price. Close-up of the screen banner. |
| 0:52–1:06 | Street-sign printout | "What does this sign say?" | "It says Main Street… No parking 8 AM to 6 PM Monday to Friday." |
| 1:06–1:22 | Walk toward a chair/box on the floor, steps if possible | "Is the path clear?" | **STOP — red banner** + spoken warning first, "Do not walk forward…" ; move the obstacle, ask again → "Path looks clear… keep using your cane." |
| 1:22–1:30 | Wide shot | "Say that again." | Repeats. End card: *Seeing Eye · MiniCPM-o 5 + MiniCPM-V + MiniCPM-OCR on PineaCam* + repo link. |

Tips
* Say one thing at a time; wait for the answer to finish. If echo is bad, lower `SEEINGEYE_VOLUME` (re-run `activate.sh`).
* Film the red STOP banner at least once — it is the visual hook.
* Show a second language: ask "我面前有什么？" — it answers in Mandarin and the banner shows Chinese.
* If the realtime model is unavailable, narrate over the `curl` outputs of `scripts/test_tool.sh` only as a backup; the submission should show the voice flow.
