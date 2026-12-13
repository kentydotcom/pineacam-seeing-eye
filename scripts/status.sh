#!/usr/bin/env bash
# Which Harness profile is live, and is the Seeing Eye tool server up?
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
ssh $SSH_OPTS "root@$BOARD" 'python3 /root/seeingeye/seeingeye_profile.py status; curl -s http://127.0.0.1:8791/health; echo'
