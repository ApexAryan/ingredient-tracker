#!/bin/sh
# The full recall check, once a day on a Mac: FDA's early alerts can't be read from GitHub.
#   ./daily_recalls.sh install   check every day at 10:00, or when the Mac next wakes up or is logged in to
#   ./daily_recalls.sh remove    stop doing that
#   ./daily_recalls.sh now       check now, even if it was done today
# It works in its own copy of the code, because macOS keeps background jobs out of the Desktop folder.
# If a step fails nothing is uploaded, and the site itself warns when the alerts get old.
set -eu
LABEL=com.ingredient-tracker.recalls
COPY="$HOME/Library/Application Support/ingredient-tracker"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/ingredient-tracker-recalls.log"

install() {
  cd "$(dirname "$0")"
  [ -d "$COPY/.git" ] || git clone -q --depth 1 --branch main "$(git remote get-url origin)" "$COPY"
  git -C "$COPY" config user.name "$(git config user.name)"
  git -C "$COPY" config user.email "$(git config user.email)"
  cat > "$PLIST" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/usr/bin/caffeinate</string><string>-i</string><string>/bin/sh</string><string>$COPY/daily_recalls.sh</string><string>daily</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string></dict>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>10</integer><key>Minute</key><integer>0</integer></dict>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict></plist>
END
  plutil -lint -s "$PLIST"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "Scheduled for 10:00 every day. Log: $LOG"
}

remove() {
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Stopped. Its copy of the code is still in $COPY"
}

check() {
  cd "$COPY"
  echo "$(date '+%Y-%m-%d %H:%M') starting"
  for _ in 1 2 3 4 5 6; do curl -s -o /dev/null -m 10 https://github.com && break; sleep 20; done # Wi-Fi can be slow after waking
  git fetch -q --depth 1 origin main
  git reset -q --hard FETCH_HEAD
  rm -rf last result
  mkdir last
  git fetch -q --depth 1 origin recalls
  git show FETCH_HEAD:alerts.json > last/alerts.json
  if [ "$1" = daily ] && python3 -c 'import json, sys
from datetime import datetime, timezone
read = datetime.fromisoformat(json.load(open("last/alerts.json"))["checked"])
sys.exit((datetime.now(timezone.utc) - read).total_seconds() > 20 * 3600)'; then
    echo "The alerts were read less than 20 hours ago, so there is nothing to do."
    return
  fi
  python3 -m ingredient_tracker.recalls result last
  ./publish_recalls.sh result "$(git remote get-url origin)"
}

case "${1:-}" in
  install) install ;;
  remove) remove ;;
  now | daily) check "$1" ;;
  *) sed -n '2,7s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac
