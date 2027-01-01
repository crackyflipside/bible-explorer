#!/usr/bin/env bash
# Bible Explorer control (loopback only; no tunnel - personal, non-public). Separate from every other project on this box.
#   ./ctl.sh start|stop|restart|status          the Bible Explorer web server only (pid file app/server.pid)
#   ./ctl.sh ollama-start|ollama-stop           this project's own box Ollama: 127.0.0.1:11435, models in box-ollama/models (pid file box-ollama/serve.pid)
# Every stop signals only the pid in this project's own pid file, and only if that pid is still the expected Bible Explorer process
# (its working directory and command line match). No process is ever found or killed by name or command-line pattern.
cd "$(dirname "$0")"; ROOT=$PWD
SRV_PID=app/server.pid; OL_PID=box-ollama/serve.pid
alive() { [ -n "$1" ] && kill -0 "$1" 2>/dev/null; }
# ours PID EXPECTED_CWD_SUFFIX EXPECTED_CMDLINE_FRAGMENT
ours() { local p=$1; alive "$p" || return 1
  local cwd; cwd=$(readlink "/proc/$p/cwd" 2>/dev/null) || return 1
  local cmd; cmd=$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)
  case "$cwd" in "$ROOT$2") ;; *) return 1;; esac
  case "$cmd" in *"$3"*) return 0;; *) return 1;; esac; }
start_srv() {
  if ours "$(cat $SRV_PID 2>/dev/null)" /app "server.py"; then echo "server already up (pid $(cat $SRV_PID))"; return; fi
  (cd app; exec env -u OLLAMA_HOST -u OLLAMA_MODELS BIBLE_OLLAMA_HOST=${BIBLE_OLLAMA_HOST:-http://127.0.0.1:11435} BIBLE_AI_MODEL=${BIBLE_AI_MODEL:-qwen3.5:2b} \
     nohup python3 server.py >> server.log 2>&1 & echo $! > server.pid)
  sleep 1; tail -1 app/server.log; }
stop_one() { local f=$1 cwd=$2 cmd=$3 name=$4 p; p=$(cat "$f" 2>/dev/null)
  if ours "$p" "$cwd" "$cmd"; then kill "$p"; for i in 1 2 3 4 5 6 7 8 9 10; do alive "$p" || break; sleep 0.3; done; echo "$name stopped (pid $p)"; rm -f "$f"
  elif [ -n "$p" ]; then echo "$name: pid $p in $f is not a running Bible Explorer $name; not signalling anything; pid file kept"
  else echo "$name: no pid file"; fi; }
case "${1:-status}" in
  start) start_srv ;;
  stop) stop_one $SRV_PID /app "server.py" server ;;
  restart) stop_one $SRV_PID /app "server.py" server; sleep 1; start_srv ;;
  ollama-start)
    if ours "$(cat $OL_PID 2>/dev/null)" "" "box-ollama/v0.40.21/bin/ollama"; then echo "box ollama already up"; exit 0; fi
    (env OLLAMA_HOST=127.0.0.1:11435 OLLAMA_MODELS=$ROOT/box-ollama/models nohup box-ollama/v0.40.21/bin/ollama serve >> box-ollama/serve.log 2>&1 & echo $! > $OL_PID)
    sleep 2; curl -s http://127.0.0.1:11435/api/version; echo ;;
  ollama-stop) stop_one $OL_PID "" "box-ollama/v0.40.21/bin/ollama" "box ollama" ;;
  status)
    echo "server: $(ours "$(cat $SRV_PID 2>/dev/null)" /app "server.py" && echo "up pid $(cat $SRV_PID) http://127.0.0.1:8796" || echo down)"
    echo "box ollama: $(ours "$(cat $OL_PID 2>/dev/null)" "" "box-ollama/v0.40.21/bin/ollama" && echo "up pid $(cat $OL_PID) 127.0.0.1:11435" || echo down)" ;;
  *) echo "usage: $0 start|stop|restart|status|ollama-start|ollama-stop"; exit 2 ;;
esac
