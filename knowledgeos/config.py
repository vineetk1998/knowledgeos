"""Configuration loading and management for KnowledgeOS."""

from __future__ import annotations

import copy
import logging
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

CONFIG_DIR = Path.home() / ".knowledge-os"
CONFIG_FILE = CONFIG_DIR / "config.yaml"

DEFAULT_CONFIG: dict = {
    "enabled": True,
    "daemon": {
        "poll_interval_seconds": 2,
        "idle_threshold_seconds": 300,
    },
    "recording": {
        "excluded_apps": [
            "com.1password.1password",
            "com.apple.keychainaccess",
        ],
        "excluded_url_patterns": [
            r"^https://.*\.bank\.com",
            r"^https://accounts\.google\.com",
        ],
        "app_behaviors": {
            "com.google.Chrome": {
                "capture_url": True,
                "extract_content": True,
                "capture_screenshots": False,
            },
            "com.microsoft.VSCode": {
                "capture_url": False,
                "extract_content": True,
                "capture_screenshots": False,
            },
            "default": {
                "capture_url": False,
                "capture_screenshots": False,
                "extract_content": False,
                "ocr_fallback": False,
            },
        },
    },
    "screenshots": {
        "enabled": False,
        "ocr_fallback_enabled": True,
        "jpeg_quality": 60,
        "retention_days": 30,
        "persist_after_ocr": False,
    },
    "extraction": {
        "youtube_transcripts": True,
        "article_extraction": True,
        "min_segment_duration_seconds": 5,
    },
    "hotkey": {
        "highlight": "<cmd>+<shift>+h",
    },
    "ai": {
        "cli_tool": "claude",
        "cli_command_template": "{cli} --prompt {prompt_file}",
        "fallback_cli": None,
        "access": {
            "default_allowed": True,
            "denied_apps": [],
            "denied_domains": [],
        },
    },
    "journal": {
        "default_visibility": "private",
        "periods": ["daily", "weekly", "monthly"],
        "share_format": "markdown",
    },
    "data": {
        "db_path": str(CONFIG_DIR / "data" / "knowledge.db"),
        "backup_frequency": "daily",
    },
}

_config: dict | None = None


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base, returning a new dict."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def ensure_config() -> Path:
    """Create ~/.knowledge-os/ and default config.yaml if they don't exist.

    Returns the path to the config directory.
    """
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    (CONFIG_DIR / "data").mkdir(parents=True, exist_ok=True)
    (CONFIG_DIR / "logs").mkdir(parents=True, exist_ok=True)

    if not CONFIG_FILE.exists():
        log.info("Creating default config at %s", CONFIG_FILE)
        with open(CONFIG_FILE, "w") as f:
            yaml.safe_dump(
                DEFAULT_CONFIG,
                f,
                default_flow_style=False,
                sort_keys=False,
            )
    return CONFIG_DIR


def load_config() -> dict:
    """Load config from disk, merging user overrides with defaults."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            user_config = yaml.safe_load(f) or {}
        return _deep_merge(DEFAULT_CONFIG, user_config)
    return copy.deepcopy(DEFAULT_CONFIG)


def get_config() -> dict:
    """Get the current config (singleton, loaded once)."""
    global _config
    if _config is None:
        _config = load_config()
    return _config


def reload_config() -> dict:
    """Force-reload config from disk."""
    global _config
    _config = load_config()
    return _config
