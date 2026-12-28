#!/usr/bin/env python3
"""Rupa G20S media remote control for HA."""
import os, json, subprocess, sys, time, signal

TV_ENTITY = os.environ.get("TV_ENTITY", "media_player.lounge_tv")
INPUT_DEVICE = "/dev/input/event7"

KEY_MAP = {
    115: ("media_player", "volume_up", "KEY_VOLUMEUP"),
    114: ("media_player", "volume_down", "KEY_VOLUMEDOWN"),
    113: ("media_player", "volume_mute", "KEY_MUTE"),
    164: ("media_player", "media_play_pause", "KEY_PLAYPAUSE"),
    165: ("media_player", "media_next_track", "KEY_NEXT"),
    163: ("media_player", "media_previous_track", "KEY_PREVIOUS"),
    119: ("media_player", "media_stop", "KEY_STOP"),
    116: ("media_player", "toggle", "KEY_POWER"),
    104: ("media_player", "media_next_track", "KEY_CHANNELUP"),
    109: ("media_player", "media_previous_track", "KEY_CHANNELDOWN"),
    103: ("media_player", "media_previous_track", "KEY_UP"),
    108: ("media_player", "media_next_track", "KEY_DOWN"),
    105: ("media_player", "volume_down", "KEY_LEFT"),
    106: ("media_player", "volume_up", "KEY_RIGHT"),
    28: ("media_player", "media_play_pause", "KEY_ENTER"),
}

def call_ha(domain, service, entity_id):
    tok = os.environ.get("SUPERVISOR_TOKEN", "")
    hdr = "Authorization: Bearer" + " " + tok
    url = "http://supervisor/core/api/services/" + domain + "/" + service
    data = json.dumps({"entity_id": entity_id})
    try:
        r = subprocess.run(["curl", "-s", "-m", "3", "-H", hdr,
                           "-H", "Content-Type: application/json",
                           "-d", data, url],
                          capture_output=True, text=True, timeout=5)
        return r.returncode == 0
    except:
        return False

def main():
    from evdev import InputDevice, ecodes

    for attempt in range(30):
        if os.path.exists(INPUT_DEVICE):
            break
        time.sleep(1)
    else:
        print("Device not found", file=sys.stderr)
        sys.exit(1)

    dev = InputDevice(INPUT_DEVICE)
    print("Ready. Listening on", dev.name, file=sys.stderr)
    dev.grab()

    running = True
    def handler(signum, frame):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)

    try:
        for event in dev.read_loop():
            if not running:
                break
            if event.type == ecodes.EV_KEY and event.value == 1:
                if event.code in KEY_MAP:
                    domain, service, key_name = KEY_MAP[event.code]
                    print(key_name, "->", domain + "." + service, file=sys.stderr)
                    call_ha(domain, service, TV_ENTITY)
    finally:
        try:
            dev.ungrab()
        except:
            pass

if __name__ == "__main__":
    main()