#!/usr/bin/env sh

# Called by systemd as ExecStop. systemd sets $MAINPID to the JVM's PID.
TIMEOUT=60

if [ -z "${MAINPID}" ] || [ "${MAINPID}" -le 1 ] 2>/dev/null; then
    echo "MAINPID not set; is this running under systemd? Nothing to stop."
    exit 0
fi

echo "Sending SIGTERM to Minecraft server (PID ${MAINPID})..."
kill -TERM "${MAINPID}" 2>/dev/null || { echo "Process already gone."; exit 0; }

ELAPSED=0
while kill -0 "${MAINPID}" 2>/dev/null; do
    if [ "${ELAPSED}" -ge "${TIMEOUT}" ]; then
        echo "Server did not stop within ${TIMEOUT}s; leaving it to systemd."
        exit 0
    fi
    sleep 2
    ELAPSED=$((ELAPSED + 2))
done
echo "Server stopped cleanly."
