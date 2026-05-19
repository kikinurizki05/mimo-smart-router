"""
Configuration loader — reads from config.yaml and environment variables.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class MiMoConfig:
    api_key: str = ""
    base_url: str = "https://platform.xiaomimimo.com/api/v1"
    model: str = "mimo-v2.5-instruct"
    tts_model: str = "mimo-v2.5-tts"
    tts_voice: str = "default"
    timeout: int = 60


@dataclass
class PremiumConfig:
    api_key: str = ""
    base_url: str = "http://localhost:20128/v1"
    model: str = "kr/claude-sonnet-4.5"
    timeout: int = 120


@dataclass
class RouterConfig:
    port: int = 8800
    host: str = "0.0.0.0"
    default_route: str = "premium"
    log_file: str = "router.log"


@dataclass
class AppConfig:
    router: RouterConfig = field(default_factory=RouterConfig)
    mimo: MiMoConfig = field(default_factory=MiMoConfig)
    premium: PremiumConfig = field(default_factory=PremiumConfig)


def load_config(config_path: str = "config.yaml") -> AppConfig:
    """Load config from YAML file, then override with env vars."""
    config = AppConfig()

    # Load YAML if exists
    path = Path(config_path)
    if path.exists():
        with open(path) as f:
            data = yaml.safe_load(f) or {}

        if "router" in data:
            for k, v in data["router"].items():
                if hasattr(config.router, k):
                    setattr(config.router, k, v)

        if "mimo" in data:
            for k, v in data["mimo"].items():
                if hasattr(config.mimo, k):
                    setattr(config.mimo, k, v)

        if "premium" in data:
            for k, v in data["premium"].items():
                if hasattr(config.premium, k):
                    setattr(config.premium, k, v)

    # Override with environment variables
    config.mimo.api_key = os.getenv("MIMO_API_KEY", config.mimo.api_key)
    config.mimo.base_url = os.getenv("MIMO_BASE_URL", config.mimo.base_url)
    config.mimo.model = os.getenv("MIMO_MODEL", config.mimo.model)

    config.premium.api_key = os.getenv("PREMIUM_API_KEY", config.premium.api_key)
    config.premium.base_url = os.getenv("PREMIUM_BASE_URL", config.premium.base_url)
    config.premium.model = os.getenv("PREMIUM_MODEL", config.premium.model)

    config.router.port = int(os.getenv("ROUTER_PORT", str(config.router.port)))

    return config
