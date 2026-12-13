#!/usr/bin/env bash
# Demo Factory v2: build the frontend and serve app + API on :8604.  usage: ./run.sh start|stop|restart|build
cd "$(dirname "$0")"
PORT=8604; PY=.venv/bin; PID=server/uvicorn.pid; LOG=server/uvicorn.log
stop() { [ -f $PID ] && kill "$(cat $PID)" 2>/dev/null; rm -f $PID; }
build() { (cd web && npm run build --silent); }
start() { setsid nohup $PY/uvicorn server.app:app --host 0.0.0.0 --port $PORT > $LOG 2>&1 & echo $! > $PID; sleep 1.5; curl -s -o /dev/null -w "Demo Factory on :$PORT -> %{http_code}\n" http://127.0.0.1:$PORT/; }
case "$1" in start) start;; stop) stop;; build) build;; restart|*) stop; build; start;; esac
