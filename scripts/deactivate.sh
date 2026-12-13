#!/usr/bin/env bash
# Put back the Harness config that was live before scripts/activate.sh (refuses if another project changed it since;
# add --force to override). Exit O5 Harness on the board first.
#   BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/deactivate.sh [--force]
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
ssh $SSH_OPTS "root@$BOARD" "python3 /root/seeingeye/seeingeye_profile.py restore $*"
