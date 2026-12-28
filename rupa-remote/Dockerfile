ARG BUILD_FROM
FROM $BUILD_FROM

RUN apk add --no-cache python3 py3-evdev

COPY ha_remote_ctl.py /usr/bin/ha_remote_ctl.py

RUN chmod +x /usr/bin/ha_remote_ctl.py && \
    echo '#!/bin/sh' > /run.sh && \
    echo 'set -e' >> /run.sh && \
    echo 'echo "Starting Rupa Remote Control..."' >> /run.sh && \
    echo 'exec python3 /usr/bin/ha_remote_ctl.py' >> /run.sh && \
    chmod +x /run.sh