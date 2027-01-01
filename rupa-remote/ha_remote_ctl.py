#!/usr/bin/env python3
"""Rupa G20S media remote control for HA. Supports short/long press."""
import os, json, sys, time, signal
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

TV_ENTITY = os.environ.get("TV_ENTITY", "media_player.living_room_lounge_tv_qe65q7fna")
INPUT_DEVICE = "/dev/input/by-id/usb-HAOBO_Technology_USB_Composite_Device_8545124150353439-if02-event-kbd"
LONG_PRESS_MS = 500  # hold longer than this = long press

def log(msg):
    print(msg, file=sys.stderr, flush=True)

# Default key mapping: code -> (domain, service, label)
DEFAULT_KEY_MAP = {}

def load_key_map():
    """Load key map from addon config, merging with defaults."""
    mapping = dict(DEFAULT_KEY_MAP)

    # Try addon options first (/data/options.json)
    custom = None
    try:
        with open("/data/options.json") as f:
            opts = json.load(f)
        key_config_str = opts.get("key_config", "").strip()
        if key_config_str:
            custom = json.loads(key_config_str)
            log("Loaded key config from addon options")
    except (FileNotFoundError, json.JSONDecodeError) as e:
        log(f"No key config in addon options: {e}")

    # Fallback: file on config volume
    if not custom:
        try:
            with open("/config/rupa_remote_keys.json") as f:
                custom = json.load(f)
            log("Loaded key config from /config/rupa_remote_keys.json")
        except (FileNotFoundError, json.JSONDecodeError) as e:
            log(f"No custom key file: {e}")

    if custom:
        for key_str, cfg in custom.items():
            code = int(key_str)
            domain = cfg.get("domain", "media_player")
            service = cfg.get("service", "")
            label = cfg.get("label", f"KEY_CUSTOM_{code}")
            if service:
                mapping[code] = (domain, service, label)
                log(f"  Key {code}: {domain}.{service}")
    else:
        log("Using default key map")

    return mapping

def load_custom_config():
    """Load custom config (entity_id overrides, short/long press) from all sources."""
    config = {}
    try:
        with open("/data/options.json") as f:
            opts = json.load(f)
        key_config_str = opts.get("key_config", "").strip()
        if key_config_str:
            config = json.loads(key_config_str)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    try:
        with open("/config/rupa_remote_keys.json") as f:
            config.update(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return config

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

def call_ha(domain, service, entity_id, ha_token="", service_data=None):
    payload = {"entity_id": entity_id}
    if service_data:
        payload.update(service_data)
    body = json.dumps(payload).encode()

    tok = os.environ.get("SUPERVISOR_TOKEN", "")
    if tok:
        url = "http://supervisor/core/api/services/" + domain + "/" + service
        req = Request(url, data=body, method="POST")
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
        url = "http://homeassistant:80/api/services/" + domain + "/" + service
        req = Request(url, data=body, method="POST")
        req.add_header("Authorization", "Bearer " + ha_token)
        req.add_header("Content-Type", "application/json")
        try:
            with urlopen(req, timeout=5) as resp:
                return True
        except (HTTPError, URLError, Exception):
            pass

    return False

def ha_get_state(entity_id, ha_token=""):
    """Read entity state from HA and return attributes dict, or None on failure."""
    tok = os.environ.get("SUPERVISOR_TOKEN", "")
    if tok:
        url = "http://supervisor/core/api/states/" + entity_id
        req = Request(url, method="GET")
        req.add_header("Authorization", "Bearer " + tok)
        try:
            with urlopen(req, timeout=5) as resp:
                return json.load(resp)
        except Exception:
            pass
    if not ha_token:
        ha_token = load_config_token()
    if ha_token:
        url = "http://homeassistant:80/api/states/" + entity_id
        req = Request(url, method="GET")
        req.add_header("Authorization", "Bearer " + ha_token)
        try:
            with urlopen(req, timeout=5) as resp:
                return json.load(resp)
        except Exception:
            pass
    return None

def handle_step_volume(cfg, ha_token, entity_id):
    """Read current volume, apply step, and set new volume.
    cfg must have 'step' (float, e.g. 0.05 for +5%, -0.05 for -5%).
    """
    step = cfg.get("step", 0)
    state = ha_get_state(entity_id, ha_token)
    if not state:
        log("  Failed to read current volume state")
        return
    current = state.get("attributes", {}).get("volume_level")
    if current is None:
        log(f"  Entity {entity_id} has no volume_level attribute")
        return
    new_vol = max(0.0, min(1.0, current + step))
    log(f"  Volume step: {current*100:.0f}% -> {new_vol*100:.0f}% (step: {step*100:+.0f}%)")
    call_ha("media_player", "volume_set", entity_id, ha_token, {"volume_level": new_vol})

def resolve_action(cfg, press_type):
    """Resolve action from config dict.
    
    New format: {"short_press": {...}, "long_press": {...}}
    Old format: {"domain": ..., "service": ..., "entity_id": ..., "data": ...}
    """
    if press_type == "short" and "short_press" in cfg:
        return cfg["short_press"]
    if press_type == "long" and "long_press" in cfg:
        return cfg["long_press"]
    # Fall back to flat format
    return cfg

def main():
    log("Rupa Remote Control v1.14.0 starting...")
    log(f"Default entity: {TV_ENTITY}")
    log(f"Input device: {INPUT_DEVICE}")

    KEY_MAP = load_key_map()
    custom_config = load_custom_config()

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
    test_result = ha_get_state(TV_ENTITY, config_token) is not None
    log(f"HA API test: {'OK' if test_result else 'FAILED'}")

    dev.grab()

    running = True
    def handler(signum, frame):
        nonlocal running
        running = False
        log("Shutting down...")
    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)

    # Track key press state for long press detection
    # key_code -> {"press_time": float, "long_fired": bool}
    key_state = {}

    try:
        for event in dev.read_loop():
            if not running:
                break
            if event.type != ecodes.EV_KEY:
                continue

            code = event.code
            value = event.value  # 1=press, 2=auto-repeat, 0=release

            # Look up key in config
            cfg = custom_config.get(str(code), {})
            use_short_long = "short_press" in cfg or "long_press" in cfg

            if use_short_long:
                # --- Short/long press mode ---
                if value == 1:
                    # Key pressed down
                    key_state[code] = {"press_time": time.time(), "long_fired": False}

                elif value == 2:
                    # Auto-repeat (held down)
                    state = key_state.get(code)
                    if state and not state["long_fired"]:
                        elapsed = (time.time() - state["press_time"]) * 1000
                        if elapsed >= LONG_PRESS_MS:
                            action = resolve_action(cfg, "long")
                            domain = action.get("domain", "media_player")
                            service = action.get("service", "")
                            entity_id = action.get("entity_id", TV_ENTITY)
                            service_data = action.get("data")
                            if "step" in action and domain == "media_player" and service in ("volume_up", "volume_down", "volume_set"):
                                handle_step_volume(action, config_token, entity_id)
                            else:
                                log(f"LONG press: code {code} -> {domain}.{service} on {entity_id}")
                                call_ha(domain, service, entity_id, config_token, service_data)
                            state["long_fired"] = True

                elif value == 0:
                    # Key released
                    state = key_state.pop(code, None)
                    if state and not state["long_fired"]:
                        action = resolve_action(cfg, "short")
                        domain = action.get("domain", "media_player")
                        service = action.get("service", "")
                        entity_id = action.get("entity_id", TV_ENTITY)
                        service_data = action.get("data")
                        if "step" in action and domain == "media_player" and service in ("volume_up", "volume_down", "volume_set"):
                            handle_step_volume(action, config_token, entity_id)
                        else:
                            log(f"SHORT press: code {code} -> {domain}.{service} on {entity_id}")
                            call_ha(domain, service, entity_id, config_token, service_data)

            else:
                # --- Legacy flat mode (existing behavior) ---
                if value in (1, 2) and code in KEY_MAP:
                    domain, service, key_name = KEY_MAP[code]
                    entity_id = cfg.get("entity_id", TV_ENTITY)
                    service_data = cfg.get("data")
                    # Check for step-based volume
                    if "step" in cfg and domain == "media_player" and service in ("volume_up", "volume_down", "volume_set"):
                        handle_step_volume(cfg, config_token, entity_id)
                    else:
                        log(f"Key press: {key_name} (code {code}) -> {domain}.{service} on {entity_id}" +
                            (f" data={service_data}" if service_data else ""))
                        call_ha(domain, service, entity_id, config_token, service_data)
                elif value == 1 and code not in KEY_MAP:
                    log(f"Unmapped key: code {code}")

    finally:
        try:
            dev.ungrab()
        except:
            pass

if __name__ == "__main__":
    main()