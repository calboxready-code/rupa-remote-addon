FROM alpine:3.20

RUN apk add --no-cache python3 py3-evdev

COPY ha_remote_ctl.py /usr/bin/ha_remote_ctl.py
COPY run.sh /run.sh
RUN chmod +x /usr/bin/ha_remote_ctl.py /run.sh

CMD ["/run.sh"]