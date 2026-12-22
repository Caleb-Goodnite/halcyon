#!/bin/bash
# Runs inside the live session (as its user): opens every Halcyon app and every Settings pane for a
# few seconds, four at a time, and reports any that quit early or print a Python error.
pid=$(pgrep -u "$(id -u)" -x xfce4-session | head -1)
while IFS= read -r -d '' kv; do export "${kv?}"; done < "/proc/$pid/environ"
out=$(mktemp -d)
echo hello > "$out/sample.txt"
list=("halcyon-about" "halcyon-audio" "halcyon-calculator" "halcyon-connect-server" "halcyon-control-center"
      "halcyon-dms" "halcyon-forcequit" "halcyon-horizon" "halcyon-music" "halcyon-notifications"
      "halcyon-privacy" "halcyon-quickview $out/sample.txt" "halcyon-script-editor" "halcyon-store"
      "halcyon-sysinfo" "halcyon-welcome" "sudo -nE /usr/lib/halcyon/recovery --window")
for p in general desktop dock notifications displays battery keyboard trackpad sound network users datetime startup update; do
    list+=("halcyon-settings $p")
done
one() {
    local log="$out/$1.log" rc; shift
    # shellcheck disable=SC2086
    timeout 9 $1 >"$log" 2>&1; rc=$?
    if grep -q Traceback "$log"; then echo "APPFAIL $1 (error)"; tail -n 12 "$log"
    elif [ $rc -ne 124 ] && [ $rc -ne 0 ]; then echo "APPFAIL $1 (status $rc)"; tail -n 12 "$log"
    elif [ $rc -eq 0 ]; then echo "APPQUIT $1"
    else echo "APPOK $1"; fi
}
i=0
for a in "${list[@]}"; do
    i=$((i + 1)); one "$i" "$a" &
    [ $((i % 4)) -eq 0 ] && wait
done
wait
for p in xfwm4 xfce4-panel xfdesktop; do pgrep -x "$p" >/dev/null || echo "APPFAIL $p isn't running"; done
for p in halcyon-dock halcyon-agent halcyon-wifi auth-agent; do pgrep -f "$p" >/dev/null || echo "APPFAIL $p isn't running"; done
ls /run/user/"$(id -u)"/halcyon/crashes 2>/dev/null | sed 's/^/CRASHNOTE /'
echo "== failed services"; systemctl --failed --no-legend --plain
echo "== session errors"; journalctl -b --no-pager -q 2>/dev/null | grep -E 'Traceback|segfault|core dumped' | tail -20
