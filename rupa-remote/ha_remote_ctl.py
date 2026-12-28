#!/usr/bin/env python3
"""Rupa G20S media remote control for HA."""
import os, json, sys, time, signal
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

TV_ENTITY = os.environ.get("TV_ENTITY", "media_player.living_room_lounge_tv_qe65q7fna")
INPUT_DEVICE = "/dev/input/event7"
CONFIG_FILE = "/config/rupa_remote_keys.json"

def log(msg):
    print(msg, file=sys.stderr, flush=True)

# Default key mapping
DEFAULT_KEY_MAP = {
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

def load_key_map():
    """Load key map from config file, merging with defaults."""
    mapping = dict(DEFAULT_KEY_MAP)
    try:
        with open(CONFIG_FILE) as f:
            custom = json.load(f)
        for key_str, cfg in custom.items():
            code = int(key_str)
            domain = cfg.get("domain", "media_player")
            service = cfg.get("service", "")
            label = cfg.get("label", f"KEY_CUSTOM_{code}")
            if service:
                mapping[code] = (domain, service, label)
                log(f"  Custom key: {code} -> {domain}.{service}")
        log(f"Loaded custom key map from {CONFIG_FILE}")
    except FileNotFoundError:
        log(f"No custom key map found at {CONFIG_FILE}, using defaults")
    except (json.JSONDecodeError, ValueError) as e:
        log(f"Error loading {CONFIG_FILE}: {e}")
    return mapping

def get_key_entity(code, custom_config):
    """Check if a key has a custom entity_id override."""
    key_cfg = custom_config.get(str(code), {})
    return key_cfg.get("entity_id", TV_ENTITY)

def load_config_token():
    """Try to load ha_token from addon config or /config/rupa_token.txt."""
    for path in ["/data/options.json"]:
        try:
            with open(path) as f:
                opts = json.load(f)
            token = opts.get("ha_token", "").strip()
            if token:
                return token
        except (FileNotFoundError, json.JSONDecodeError):
            pass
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
    tok = os.environ.get("SUPERVISOR_TOKEN", "")
    if tok:
        url = "http://supervisor/core/api/services/" + domain + "/" + service
        data = json.dumps({"entity_id": entity_id}).encode()
        req = Request(url, data=data, method="POST")
        req.add_header("Authorization", "Bearer " + tok)
        req.add_header("Content-Type", "application/json")
        try:
            with urlopen(req, timeout=5) as resp:
                return True
        except HTTPError as e:
            if e.code != 401:
                return False
        except (URLError, Exception):
            pass

    if not ha_token:
        ha_token = load_config_token()

    if ha_token:
        url = "http://localhost:80/api/services/" + domain + "/" + service
        data = json.dumps({"entity_id": entity_id}).encode()
        req = Request(url, data=data, method="POST")
        req.add_header("Authorization", "Bearer " + ha_token)
        req.add_header("Content-Type", "application/json")
        try:
            with urlopen(req, timeout=5) as resp:
                return True
        except (HTTPError, URLError, Exception):
            pass

    return False

def main():
    log("Rupa Remote Control starting...")
    log(f"Default entity: {TV_ENTITY}")
    log(f"Input device: {INPUT_DEVICE}")

    KEY_MAP = load_key_map()
    custom_config = {}
    try:
        with open(CONFIG_FILE) as f:
            custom_config = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    supervisor_token = os.environ.get("SUPERVISOR_TOKEN", "")
    config_token = load_config_token()
    log(f"SUPERVISOR_TOKEN: {'set' if supervisor_token else 'NOT SET'}")
    log(f"HA token: {'set' if config_token else 'NOT SET'}")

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
                    entity_id = get_key_entity(event.code, custom_config)
                    log(f"Key press: {key_name} (code {event.code}) -> {domain}.{service} on {entity_id}")
                    call_ha(domain, service, entity_id, config_token)
                else:
                    log(f"Unmapped key: code {event.code}")
    finally:
        try:
            dev.ungrab()
        except:
            pass

if __name__ == "__main__":
    main()