#!/bin/sh
set -eu
# Dedicated worker. Downloads documents from Supabase Storage into memory,
# processes them, and never uses container disk as permanent storage.
exec python -m app.worker
