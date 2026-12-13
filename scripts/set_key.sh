#!/usr/bin/env bash
# Store YOUR personal MAP API key on the board only (never in the repo, shell history or chat):
#   BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/set_key.sh
# It is written to /root/seeingeye/seeingeye.env (chmod 600). The next scripts/activate.sh also puts it into
# foreground.apiKey of the Harness profile (docs/03: a non-empty apiKey is used before the QR binding), which is how
# the realtime o5 model gets your access. This script does not modify the live /root/o5_config.json.
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
read -rsp "MAP personal API key (input hidden): " KEY; echo
[ -n "$KEY" ] || { echo "empty key"; exit 1; }
printf '%s' "$KEY" | ssh $SSH_OPTS "root@$BOARD" 'python3 -c "
import os, sys
key = sys.stdin.read().strip()
if not key:
    sys.exit(\"no key received on stdin - nothing written\")
env = \"/root/seeingeye/seeingeye.env\"
lines = [l for l in open(env).read().splitlines() if not l.startswith(\"MAP_API_KEY=\")] if os.path.exists(env) else []
os.umask(0o077)
open(env + \".tmp\", \"w\").write(\"\n\".join([\"MAP_API_KEY=\" + key] + lines) + \"\n\")
os.chmod(env + \".tmp\", 0o600); os.replace(env + \".tmp\", env)
print(\"key stored in %s (not printed)\" % env)
" && systemctl restart seeingeye && sleep 2 && curl -s http://127.0.0.1:8791/health; echo'
echo "Now run ./scripts/activate.sh to rebuild the Harness profile with it."
