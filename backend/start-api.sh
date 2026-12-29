#!/bin/sh
set -eu
# Bind to the platform port. Do not write vendor documents to local disk.
# Trust X-Forwarded-* only from loopback, private proxy networks, and Cloudflare.
# Render terminates public traffic on Cloudflare and a private load balancer.
# Never trust '*': a public client could spoof X-Forwarded-For and bypass rate limits.

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
DEFAULT_FORWARDED_ALLOW_IPS=$(tr -d '\r\n' < "${SCRIPT_DIR}/forwarded_allow_ips.default")
FORWARDED_ALLOW_IPS="${FORWARDED_ALLOW_IPS:-$DEFAULT_FORWARDED_ALLOW_IPS}"

case ",${FORWARDED_ALLOW_IPS}," in
  *,\**,)
    echo "FORWARDED_ALLOW_IPS cannot include '*'." >&2
    exit 1
    ;;
esac

if [ -z "${FORWARDED_ALLOW_IPS}" ]; then
  echo "FORWARDED_ALLOW_IPS is empty." >&2
  exit 1
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS}"
