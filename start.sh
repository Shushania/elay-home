#!/bin/sh
# One local checkout, one isolated interpreter. No changes to the system Python.
set -eu
umask 077
cd "$(dirname "$0")"
case "${1:-run}" in
  run|demo|try|check|setup|invite) ;;
  *) echo 'Usage: sh start.sh [demo|try|check|setup|invite]' >&2; exit 2 ;;
esac
py=.venv/bin/python
if [ ! -x "$py" ]; then
    found=''
    for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
        if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(sys.version_info < (3,10))'; then
            found="$p"
            break
        fi
    done
    if [ -z "$found" ]; then
        echo 'Install Python 3.10 or later with venv and run this command again.' >&2
        exit 1
    fi
    py="$found"
fi
case "${1:-run}" in
    try) exec "$py" -B -m elay_home --try-it ;;
    demo) exec "$py" -B -m elay_home --demo ;;
    check)
        if command -v rtk >/dev/null 2>&1; then
            RTK_TELEMETRY_DISABLED=1 rtk test "$py" -B -m unittest -v
        else
            "$py" -B -m unittest -q
        fi
        exit 0 ;;
esac
if [ "$py" != .venv/bin/python ]; then
    "$py" -m venv .venv
    py=.venv/bin/python
fi
if ! cmp -s requirements.txt .venv/elay-requirements.txt; then
    if command -v uv >/dev/null 2>&1; then
        uv pip install --python "$py" -q -r requirements.txt
    else
        "$py" -m pip install --disable-pip-version-check -q -r requirements.txt
    fi
    cp requirements.txt .venv/elay-requirements.txt
fi
if [ "${1:-run}" = invite ]; then
    exec "$py" -B -m elay_home.setup --invite
fi
if [ "${1:-run}" = setup ]; then
    exec "$py" -B -m elay_home.setup
fi
if [ ! -e "$HOME/.elay-home/settings.json" ]; then
    "$py" -B -m elay_home.setup
fi
exec "$py" -B -m elay_home --live
