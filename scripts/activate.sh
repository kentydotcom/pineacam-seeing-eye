#!/usr/bin/env bash
# Make Seeing Eye the board's live CPM Harness voice agent (backs up the current /root/o5_config.json first).
#   BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/activate.sh [--fallback-o45] [--no-overlay]
# Exit O5 Harness on the board home screen first, run this, then open O5 Harness again.
#   --fallback-o45   use realtime model MiniCPM-o-4.5-Realtime (protocol 4) while o5 access is missing (untested)
#   --realtime-model ID   any other realtime model id
# Undo with ./scripts/deactivate.sh
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
ssh $SSH_OPTS "root@$BOARD" "python3 /root/seeingeye/seeingeye_profile.py activate $*"
