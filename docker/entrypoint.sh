#!/bin/sh
set -eu
cd /app
exec python brief.py serve
