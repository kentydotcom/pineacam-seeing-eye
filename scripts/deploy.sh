#!/usr/bin/env bash
# Run on your computer (same Wi-Fi as the board):
#   BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/deploy.sh
# Copies the tool server + feeders to /root/seeingeye and starts the seeingeye systemd service (port 8791).
# It does NOT touch /root/o5_config.json - use scripts/activate.sh when you want Seeing Eye to be the live voice agent.
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
SSH="ssh $SSH_OPTS root@$BOARD"
cd "$(dirname "$0")/.."
$SSH 'mkdir -p /root/seeingeye /tmp/seeingeye && chmod 700 /root/seeingeye'
scp $SSH_OPTS board/*.py board/harness_tools.json board/seeingeye.service board/seeingeye.env.example "root@$BOARD:/root/seeingeye/"
$SSH 'cd /root/seeingeye && { [ -f seeingeye.env ] || { cp seeingeye.env.example seeingeye.env; chmod 600 seeingeye.env; }; }
chmod +x *.py
cp seeingeye.service /etc/systemd/system/seeingeye.service && systemctl daemon-reload && systemctl enable seeingeye.service && systemctl restart seeingeye.service
sleep 2; curl -s http://127.0.0.1:8791/health; echo'
echo "Deployed. Next: ./scripts/test_tool.sh, then ./scripts/activate.sh (exit O5 Harness on the board first)."
