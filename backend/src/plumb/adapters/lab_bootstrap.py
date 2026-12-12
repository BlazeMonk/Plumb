"""Python bootstrap uses a Linux process group before the Python runner exists."""

from pathlib import PurePosixPath
import shlex


def bootstrap_command(python, receipt_path):
    install = _install_python(python)
    state = shlex.quote(receipt_path)
    parent = shlex.quote(str(PurePosixPath(receipt_path).parent))
    script = f'''umask 077
mkdir -p -- {parent} || exit 1
state={state}
printf '%s' '{{"event":"starting","cleanup_confirmed":false}}' > "$state"
child= watcher= result=1
{_cleanup_script()}
trap cleanup EXIT HUP INT TERM
if ! command -v setsid >/dev/null 2>&1; then
  echo 'Python bootstrap requires the Linux setsid utility.' >&2
  result=127; exit "$result"
fi
exec 3<&0
setsid sh -c {shlex.quote(install)} </dev/null &
child=$!
printf '{{"event":"started","pid":%s,"cleanup_confirmed":false}}' "$child" > "$state"
( IFS= read -r control || :; /bin/kill -s TERM -- "-$child" 2>/dev/null || : ) <&3 &
watcher=$!
exec 3<&-
wait "$child"
result=$?
exit "$result"'''
    return shlex.join(['sh', '-c', script])


def _cleanup_script():
    return '''group_active() {
  if [ -r "/proc/$child/stat" ]; then
    process_state=$(awk '{print $3}' "/proc/$child/stat" 2>/dev/null)
    [ "$process_state" != Z ] || wait "$child" 2>/dev/null || :
  fi
  probe=$(LC_ALL=C /bin/kill -0 -- "-$child" 2>&1)
  [ $? -ne 0 ] || return 0
  case "$probe" in
    *'No such process'*) return 1 ;;
    *) return 0 ;;
  esac
}
cleanup() {
  trap - EXIT HUP INT TERM
  [ -z "$watcher" ] || kill "$watcher" 2>/dev/null || :
  clean=true
  if [ -n "$child" ]; then
    /bin/kill -s TERM -- "-$child" 2>/dev/null || :
    for delay in 1 2 3 4 5 6 7 8 9 10; do
      group_active || break
      sleep 0.1
    done
    /bin/kill -s KILL -- "-$child" 2>/dev/null || :
    for delay in 1 2 3 4 5 6 7 8 9 10; do
      group_active || break
      sleep 0.1
    done
    if group_active; then clean=false; fi
  fi
  printf '{"event":"finished","exit_code":%s,"cleanup_confirmed":%s}' "$result" "$clean" > "$state.tmp"
  mv -- "$state.tmp" "$state"
  exit "$result"
}'''


def _install_python(python):
    executable = shlex.quote(python)
    return f'''set -eu
command -v {executable} >/dev/null 2>&1 && exit 0
if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo -n"; fi
if command -v apt-get >/dev/null 2>&1; then
  $SUDO apt-get update
  $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y python3
elif command -v dnf >/dev/null 2>&1; then
  $SUDO dnf install -y python3
elif command -v yum >/dev/null 2>&1; then
  $SUDO yum install -y python3
elif command -v apk >/dev/null 2>&1; then
  $SUDO apk add python3
else
  echo 'No supported package manager for Python bootstrap.' >&2; exit 1
fi
command -v {executable} >/dev/null 2>&1'''
