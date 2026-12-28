#!/usr/bin/with-contenv bashio
set -e

bashio::log.info "Starting Rupa Remote Control addon..."

python3 /usr/bin/ha_remote_ctl.py