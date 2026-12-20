"""
Single owner of config.json: location, reading, writing and password hashing.

The password is stored as a scrypt hash in `password_hash`. If a plaintext
`password` is found (an older config, or a manual reset), it is hashed on the
next read, removed from the file, and all sessions are revoked.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.RLock()

_SCRYPT_N = 2 ** 14
_SCRYPT_R = 8
_SCRYPT_P = 1

# Shipped defaults and placeholders. Never accepted as a real password.
_KNOWN_DEFAULTS = {"", "listabob", "change-this-password", "your-secure-password", "your-password-here"}

# Settings from removed features, dropped when the config is next read.
_OBSOLETE_KEYS = ("gemini_api_key", "gemini_model", "gemini_system_prompt")


def _resolve_config_path() -> Path:
    if os.environ.get("LISTABOB_CONFIG_PATH"):
        return Path(os.environ["LISTABOB_CONFIG_PATH"])
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "config.json"
    return Path(__file__).parent.parent.parent / "config.json"


CONFIG_PATH = _resolve_config_path()
INITIAL_PASSWORD_PATH = CONFIG_PATH.parent / "initial-password.txt"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    parts = [base64.b64encode(value).decode() for value in (salt, digest)]
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${parts[0]}${parts[1]}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p)
        )
        return hmac.compare_digest(digest, base64.b64decode(expected))
    except ValueError:
        return False


def _new_revoke_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_config(config: dict) -> None:
    """Write atomically, so a crash can't leave a truncated config."""
    with _lock:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp_path = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        os.replace(temp_path, CONFIG_PATH)


def load_config() -> dict:
    """Read config.json, creating or upgrading it when needed."""
    with _lock:
        config = {}
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, encoding="utf-8-sig") as f:
                config = json.load(f)

        changed = False

        for key in _OBSOLETE_KEYS:
            if key in config:
                del config[key]
                changed = True

        if "password" in config:
            plaintext = str(config.pop("password"))
            if plaintext not in _KNOWN_DEFAULTS:
                config["password_hash"] = hash_password(plaintext)
            config["revoke_timestamp"] = _new_revoke_timestamp()
            changed = True

        if not config.get("password_hash"):
            password = secrets.token_urlsafe(12)
            INITIAL_PASSWORD_PATH.parent.mkdir(parents=True, exist_ok=True)
            INITIAL_PASSWORD_PATH.write_text(password + "\n", encoding="utf-8")
            config["password_hash"] = hash_password(password)
            config["revoke_timestamp"] = _new_revoke_timestamp()
            changed = True
            print(f"No password was set. A generated one is in {INITIAL_PASSWORD_PATH}")

        if not config.get("revoke_timestamp"):
            config["revoke_timestamp"] = _new_revoke_timestamp()
            changed = True

        if changed:
            save_config(config)
        return config


def update_config(changes: dict) -> dict:
    """Apply changes as one locked read-modify-write."""
    with _lock:
        config = load_config()
        config.update(changes)
        save_config(config)
        return config


def set_password(password: str) -> None:
    """Store a new password and revoke every existing session."""
    update_config({
        "password_hash": hash_password(password),
        "revoke_timestamp": _new_revoke_timestamp(),
    })
    INITIAL_PASSWORD_PATH.unlink(missing_ok=True)
