#!/usr/bin/env bash
# Exercise every tool endpoint on the board from your computer.
#   BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/test_tool.sh            # live camera (Harness stopped or running)
#   BOARD=... ./scripts/test_tool.sh tests/samples                                    # use the sample pictures instead
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
SSH="ssh $SSH_OPTS root@$BOARD"
post() { $SSH "curl -s -X POST http://127.0.0.1:8791/$1 -H 'Content-Type: application/json' -d '$2'; echo; echo ----"; }
$SSH 'curl -s http://127.0.0.1:8791/health; echo'
if [ -n "$1" ]; then
  $SSH 'mkdir -p /tmp/seeingeye/test'
  scp $SSH_OPTS "$1"/*.jpg "root@$BOARD:/tmp/seeingeye/test/"
  T=/tmp/seeingeye/test
  post describe "{\"question\":\"what is in front of me?\",\"debug_image_path\":\"$T/cluttered_desk.jpg\"}"
  post read "{\"question\":\"read the menu\",\"kind\":\"menu\",\"debug_image_path\":\"$T/menu.jpg\"}"
  post read "{\"question\":\"what does the sign say?\",\"kind\":\"sign\",\"debug_image_path\":\"$T/street_sign.jpg\"}"
  post find "{\"target\":\"my keys\",\"debug_image_path\":\"$T/cluttered_desk.jpg\"}"
  post find "{\"target\":\"a red umbrella\",\"debug_image_path\":\"$T/cluttered_desk.jpg\"}"
  post check_path "{\"debug_image_path\":\"$T/sidewalk_hazards.jpg\"}"
else
  post describe '{"question":"what is in front of me?"}'
  post check_path '{}'
  post find '{"target":"a cup"}'
  post read '{"question":"read any text you can see","kind":"any"}'
fi
post repeat '{}'
$SSH 'cat /tmp/seeingeye/status.json; echo'
