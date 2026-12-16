#!/usr/bin/env bash
# Starts the mock Calendly API (port 8801) and the Integration Builder (port 8800).
set -e
cd "$(dirname "$0")"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export NO_PROXY="localhost,127.0.0.1,${NO_PROXY:-}"
python -m mock_apis.calendly_mock &
MOCK_PID=$!
trap "kill $MOCK_PID 2>/dev/null" EXIT
sleep 1
echo ""
echo "  Integration Builder:  http://localhost:8800"
echo "  Mock Calendly API:    http://localhost:8801/api-docs"
echo "  AI provider:          ${LLM_PROVIDER:-demo}   (change it free in the app: AI setup)"
echo ""
python -m uvicorn app.main:app --host ${HOST:-127.0.0.1} --port 8800
