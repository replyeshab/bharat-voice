#!/bin/sh
# Run the API and (optionally) ARQ worker in one Render web service.
# On Render Free, the API must bind its port before the heavyweight worker starts.
set -u

cd /app

PORT="${PORT:-8000}"
API_BIND_TIMEOUT_SECONDS="${API_BIND_TIMEOUT_SECONDS:-90}"

case "$API_BIND_TIMEOUT_SECONDS" in
  ''|*[!0-9]*|0)
    echo "[bharatvoice] API_BIND_TIMEOUT_SECONDS must be a positive integer." >&2
    exit 1
    ;;
esac

# Database connection and statement timeouts are also applied inside Alembic's
# async engine. Keep these values visible so a stalled migration is diagnosable.
echo "[bharatvoice] Starting database migrations (connect timeout: ${DATABASE_CONNECT_TIMEOUT_SECONDS:-10}s; command timeout: ${DATABASE_COMMAND_TIMEOUT_SECONDS:-60}s)." >&2
alembic upgrade head
MIGRATION_STATUS=$?
if [ "$MIGRATION_STATUS" -ne 0 ]; then
  echo "[bharatvoice] Database migrations failed with status $MIGRATION_STATUS; API startup aborted." >&2
  exit "$MIGRATION_STATUS"
fi
echo "[bharatvoice] Database migrations completed." >&2

# Start Uvicorn before the CPU/RAM-heavy ARQ worker so Render can detect the
# web-service port without waiting for OCR/vision model initialization.
echo "[bharatvoice] Starting API on 0.0.0.0:$PORT." >&2
uvicorn app.main:app --host 0.0.0.0 --port "$PORT" &
API_PID=$!
WORKER_SUPERVISOR_PID=""

shutdown() {
  trap - INT TERM
  kill -TERM "$API_PID" 2>/dev/null || true
  if [ -n "$WORKER_SUPERVISOR_PID" ]; then
    kill -TERM "$WORKER_SUPERVISOR_PID" 2>/dev/null || true
  fi
  wait "$API_PID" 2>/dev/null || true
  if [ -n "$WORKER_SUPERVISOR_PID" ]; then
    wait "$WORKER_SUPERVISOR_PID" 2>/dev/null || true
  fi
}

trap shutdown INT TERM

# Wait only for the TCP listener, not /ready: /ready intentionally remains
# 503 until PostgreSQL, Redis, and the ARQ worker are all healthy.
API_BOUND=0
ELAPSED_SECONDS=0
while [ "$ELAPSED_SECONDS" -lt "$API_BIND_TIMEOUT_SECONDS" ]; do
  if python -c 'import socket, sys; s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=1); s.close()' "$PORT" >/dev/null 2>&1; then
    API_BOUND=1
    break
  fi
  if ! kill -0 "$API_PID" 2>/dev/null; then
    wait "$API_PID"
    API_STATUS=$?
    echo "[bharatvoice] API process exited before binding port $PORT (status $API_STATUS)." >&2
    exit "$API_STATUS"
  fi
  sleep 1
  ELAPSED_SECONDS=$((ELAPSED_SECONDS + 1))
done

if [ "$API_BOUND" -ne 1 ]; then
  echo "[bharatvoice] API did not bind port $PORT within $API_BIND_TIMEOUT_SECONDS seconds; stopping startup." >&2
  kill -TERM "$API_PID" 2>/dev/null || true
  wait "$API_PID" 2>/dev/null || true
  exit 1
fi
echo "[bharatvoice] API is listening on port $PORT." >&2

WORKER_SUPERVISOR_PID=""
if [ "${RUN_ARQ_WORKER:-true}" = "true" ]; then
  echo "[bharatvoice] Starting ARQ worker supervisor after API port bind." >&2
  (
    set +e
    ACTIVE_WORKER_PID=""

    stop_worker() {
      trap - INT TERM
      if [ -n "$ACTIVE_WORKER_PID" ]; then
        kill -TERM "$ACTIVE_WORKER_PID" 2>/dev/null || true
        wait "$ACTIVE_WORKER_PID" 2>/dev/null || true
      fi
      exit 0
    }
    trap stop_worker INT TERM

    while :; do
      arq app.worker.WorkerSettings &
      ACTIVE_WORKER_PID=$!
      wait "$ACTIVE_WORKER_PID"
      worker_status=$?
      ACTIVE_WORKER_PID=""
      echo "[bharatvoice] ARQ worker exited with status $worker_status; restarting in 5 seconds." >&2
      sleep 5 &
      ACTIVE_WORKER_PID=$!
      wait "$ACTIVE_WORKER_PID" || true
      ACTIVE_WORKER_PID=""
    done
  ) &
  WORKER_SUPERVISOR_PID=$!
else
  echo "[bharatvoice] RUN_ARQ_WORKER=false; expecting a separately deployed ARQ worker." >&2
fi

wait "$API_PID"
API_STATUS=$?
shutdown
exit "$API_STATUS"
