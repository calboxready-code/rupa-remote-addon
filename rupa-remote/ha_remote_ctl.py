#!/usr/bin/env python3
"""Rupa G20S media remote control for HA."""
import os, json, sys, time, signal
from urllib.request import Request, urlopen
from urllib.error import URLError

TV_ENTITY = os.environ.get("TV_ENTITY", "media_player.lounge_tv")
INPUT_DEVICE = "/dev/input/event7"

def log(msg):
    print(msg, file=sys.stderr, flush=True)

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
    if not tok:
        log("ERROR: SUPERVISOR_TOKEN not set")
        return False
    url = "http://supervisor/core/api/services/" + domain + "/" + service
    data = json.dumps({"entity_id": entity_id}).encode()
    req = Request(url, data=data, method="POST")
    req.add_header("Authorization", "Bearer " + tok)
    req.add_header("Content-Type", "application/json")
    log(f"Calling HA: {domain}.{service} on {entity_id}")
    try:
        with urlopen(req, timeout=5) as resp:
            body = resp.read().decode()
            log(f"HA response: HTTP {resp.status} | {body[:200]}")
            return True
    except URLError as e:
        log(f"HA error: {e}")
        return False
    except Exception as e:
        log(f"ERROR: {e}")
        return False

def main():
    log("Rupa Remote Control starting...")
    log(f"Target entity: {TV_ENTITY}")
    log(f"Input device: {INPUT_DEVICE}")
    log(f"SUPERVISOR_TOKEN set: {bool(os.environ.get('SUPERVISOR_TOKEN', ''))}")

    from evdev import InputDevice, ecodes

    for attempt in range(30):
        if os.path.exists(INPUT_DEVICE):
            break
        log(f"Waiting for {INPUT_DEVICE}... (attempt {attempt+1}/30)")
        time.sleep(1)
    else:
        log(f"FATAL: Device {INPUT_DEVICE} not found after 30s")
        for f in sorted(os.listdir("/dev/input")):
            log(f"  /dev/input/{f}")
        sys.exit(1)

    dev = InputDevice(INPUT_DEVICE)
    log(f"Ready. Listening on: {dev.name} ({dev.path})")

    log("Testing HA API connectivity...")
    test_result = call_ha("media_player", "volume_up", TV_ENTITY)
    log(f"HA API test: {'OK' if test_result else 'FAILED'}")

    dev.grab()

    running = True
    def handler(signum, frame):
        nonlocal running
        running = False
        log("Shutting down...")
    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)

    try:
        for event in dev.read_loop():
            if not running:
                break
            if event.type == ecodes.EV_KEY and event.value == 1:
                if event.code in KEY_MAP:
                    domain, service, key_name = KEY_MAP[event.code]
                    log(f"Key press: {key_name} (code {event.code}) -> {domain}.{service}")
                    call_ha(domain, service, TV_ENTITY)
                else:
                    log(f"Unmapped key: code {event.code}")
    finally:
        try:
            dev.ungrab()
        except:
            pass

if __name__ == "__main__":
    main()