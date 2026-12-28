ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base:latest
FROM $BUILD_FROM

RUN apk add --no-cache python3 py3-evdev

COPY ha_remote_ctl.py /usr/bin/ha_remote_ctl.py
RUN chmod +x /usr/bin/ha_remote_ctl.py

COPY run.sh /run.sh
RUN chmod +x /run.sh

CMD [ "/run.sh" ]