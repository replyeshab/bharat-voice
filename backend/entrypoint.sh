#!/bin/sh
# Run API + ARQ worker in one Render Docker web service.
# Render Free does not provide a separate free background-worker instance.
set -u

cd /app
alembic upgrade head

WORKER_SUPERVISOR_PID=""
if [ "${RUN_ARQ_WORKER:-true}" = "true" ]; then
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

uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" &
API_PID=$!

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
wait "$API_PID"
API_STATUS=$?
shutdown
exit "$API_STATUS"
