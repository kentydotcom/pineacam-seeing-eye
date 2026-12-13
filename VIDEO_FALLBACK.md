# Filming a real-device demo today, without MiniCPM-o 5

The live voice flow needs `minicpm-o5-realtime`, which currently returns `404 model_not_found` for this key; the organisers have been
notified. The five tools, the live-camera capture and the banner renderer run on the real PineaCam today. Film the **real board**;
no simulator footage.

## Setup
1. `export BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam"` then `./scripts/deploy.sh` (does not change the Harness config).
2. The camera can only be opened by one program. Stop anything holding it (close apps on the board's home screen) or use the sample
   pictures. If a capture says `vi init failed`, reboot the board.
3. Laptop beside the board with a large-font terminal; phone films board + laptop + scene.

## Shot flow (matches DEMO_SCRIPT.md), live camera
```bash
ssh -i ~/.ssh/pineacam root@$BOARD
curl -s -XPOST localhost:8791/describe   -H 'Content-Type: application/json' -d '{"question":"what is in front of me?"}'
curl -s -XPOST localhost:8791/find       -H 'Content-Type: application/json' -d '{"target":"my keys"}'
curl -s -XPOST localhost:8791/read       -H 'Content-Type: application/json' -d '{"question":"read the menu","kind":"menu"}'
curl -s -XPOST localhost:8791/read       -H 'Content-Type: application/json' -d '{"question":"what does the sign say?","kind":"sign"}'
curl -s -XPOST localhost:8791/check_path -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8791/repeat     -H 'Content-Type: application/json' -d '{}'
cat /tmp/seeingeye/status.json     # the text the touchscreen banner would show
```
From the laptop, `./scripts/test_tool.sh` runs the live-camera sequence and `./scripts/test_tool.sh tests/samples` runs it on the
sample pictures (useful if the live frame is overexposed).

## Voice and on-screen banner
- **Speaker:** the tool server returns text; speech comes from MiniCPM-o 5 in Harness. Add a voice-over in editing that reads each
  tool answer aloud, or read the user's question aloud as each curl runs.
- **Banner:** the big banner is drawn by the display feeder only while Harness runs. Render it to a file instead: on the board
  `cd /root/seeingeye && python3 feeder_display_overlay.py --selftest /tmp/seeingeye/banner.jpg`, or use `docs/overlay_stop.jpg` and
  `docs/overlay_info.jpg` from this repo; cut them in as inserts captioned "touchscreen banner (rendered)".
- **Caption suggestion:** "Voice uses MiniCPM-o 5 via CPM Harness; shown at tool level because o5 access is pending."

## When o5 access is enabled
`./scripts/activate.sh`, open O5 Harness, follow DEMO_SCRIPT.md with real speech; afterwards `./scripts/deactivate.sh`.
