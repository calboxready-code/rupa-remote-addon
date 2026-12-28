FROM alpine:3.20

RUN apk add --no-cache python3 py3-evdev

COPY ha_remote_ctl.py /usr/bin/ha_remote_ctl.py
RUN chmod +x /usr/bin/ha_remote_ctl.py

CMD ["python3", "/usr/bin/ha_remote_ctl.py"]