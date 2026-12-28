#!/usr/bin/env python3
"""Rupa G20S media remote control for HA."""
import os, json, sys, time, signal
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

TV_ENTITY = os.environ.get("TV_ENTITY", "media_player.living_room_lounge_tv_qe65q7fna")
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

def load_config_token():
    """Try to load ha_token from addon config or /config/rupa_token.txt."""
    # First try addon options
    for path in ["/data/options.json"]:
        try:
            with open(path) as f:
                opts = json.load(f)
            token = opts.get("ha_token", "").strip()
            if token:
                return token
        except (FileNotFoundError, json.JSONDecodeError):
            pass
    # Fallback: read from file on mapped config volume (persists across restarts)
    for path in ["/config/rupa_token.txt"]:
        try:
            with open(path) as f:
                token = f.read().strip()
            if token:
                return token
        except (FileNotFoundError,):
            pass
    return ""

def call_ha(domain, service, entity_id, ha_token=""):
    # Strategy 1: supervisor proxy
    tok = os.environ.get("SUPERVISOR_TOKEN", "")
    if tok:
        url = "http://supervisor/core/api/services/" + domain + "/" + service
        data = json.dumps({"entity_id": entity_id}).encode()
        req = Request(url, data=data, method="POST")
        req.add_header("Authorization", "Bearer " + tok)
        req.add_header("Content-Type", "application/json")
        log(f"Trying supervisor: {domain}.{service} on {entity_id}")
        try:
            with urlopen(req, timeout=5) as resp:
                body = resp.read().decode()
                log(f"Supervisor OK: HTTP {resp.status}")
                return True
        except HTTPError as e:
            log(f"Supervisor failed: HTTP {e.code}")
            if e.code != 401:
                return False
        except URLError as e:
            log(f"Supervisor unreachable: {e.reason}")
        except Exception as e:
            log(f"Supervisor error: {e}")

    # Strategy 2: direct HA API with configured token
    if not ha_token:
        ha_token = load_config_token()

    # Strategy 3: try Docker hostname homeassistant:8123 with supervisor token
    if tok:
        url = "http://homeassistant:80/api/services/" + domain + "/" + service
        data = json.dumps({"entity_id": entity_id}).encode()
        req = Request(url, data=data, method="POST")
        req.add_header("Authorization", "Bearer " + tok)
        req.add_header("Content-Type", "application/json")
        log(f"Trying homeassistant: {domain}.{service}")
        try:
            with urlopen(req, timeout=5) as resp:
                log(f"homeassistant OK: HTTP {resp.status}")
                return True
        except HTTPError as e:
            log(f"homeassistant failed: HTTP {e.code}")
        except URLError as e:
            log(f"homeassistant unreachable: {e.reason}")
        except Exception as e:
            log(f"homeassistant error: {e}")

    if ha_token:
        url = "http://localhost:80/api/services/" + domain + "/" + service
        data = json.dumps({"entity_id": entity_id}).encode()
        req = Request(url, data=data, method="POST")
        req.add_header("Authorization", "Bearer " + ha_token)
        req.add_header("Content-Type", "application/json")
        log(f"Trying direct HA: {domain}.{service} on {entity_id}")
        try:
            with urlopen(req, timeout=5) as resp:
                body = resp.read().decode()
                log(f"Direct HA OK: HTTP {resp.status}")
                return True
        except HTTPError as e:
            log(f"Direct HA failed: HTTP {e.code} - {e.read().decode()[:200]}")
        except URLError as e:
            log(f"Direct HA unreachable: {e.reason}")
        except Exception as e:
            log(f"Direct HA error: {e}")
    else:
        log("No HA token available - set ha_token in addon config")

    return False

def main():
    log("Rupa Remote Control starting...")
    log(f"Target entity: {TV_ENTITY}")
    log(f"Input device: {INPUT_DEVICE}")

    # Check auth options
    supervisor_token = os.environ.get("SUPERVISOR_TOKEN", "")
    config_token = load_config_token()
    log(f"SUPERVISOR_TOKEN: {'set' if supervisor_token else 'NOT SET'}")
    log(f"Config ha_token: {'set' if config_token else 'NOT SET'}")

    # Network discovery
    import socket
    for host in ["supervisor", "homeassistant", "hassio", "core-homeassistant", "localhost", "127.0.0.1"]:
        for port in [8123, 80, 443]:
            try:
                info = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
                ip = info[0][4][0]
                s = socket.socket()
                s.settimeout(1)
                result = s.connect_ex((ip, port))
                s.close()
                status = "OPEN" if result == 0 else f"closed ({result})"
                log(f"  NET: {host}:{port} -> {ip} ({status})")
            except socket.gaierror:
                log(f"  NET: {host}:{port} -> UNRESOLVABLE")
            except Exception as e:
                log(f"  NET: {host}:{port} -> ERROR: {e}")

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
    test_result = call_ha("media_player", "volume_up", TV_ENTITY, config_token)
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
                    call_ha(domain, service, TV_ENTITY, config_token)
                else:
                    log(f"Unmapped key: code {event.code}")
    finally:
        try:
            dev.ungrab()
        except:
            pass

if __name__ == "__main__":
    main()