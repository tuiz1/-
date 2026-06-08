"""
Configuration management using pydantic-settings.
Loads from .env file and environment variables.
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from .env and environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Exchange ---
    exchange_id: str = "binance"
    exchange_testnet: bool = True
    exchange_api_key: str = ""
    exchange_secret_key: str = ""
    exchange_password: str = ""

    # --- Proxy (for users in regions where exchanges are blocked) ---
    # Supports: http://host:port, https://host:port, socks5://host:port
    # Example: "http://127.0.0.1:7890" (Clash/V2Ray local proxy)
    http_proxy: str = ""
    https_proxy: str = ""

    # --- Database ---
    database_url: str = "sqlite+aiosqlite:///trading.db"

    # --- Logging ---
    log_level: str = "INFO"
    log_file: str = "trading.log"

    # --- Risk Defaults ---
    risk_max_position_pct: float = 0.20
    risk_max_daily_loss_pct: float = 0.05
    risk_max_consecutive_losses: int = 5
    risk_min_confidence: float = 0.60

    @property
    def is_configured(self) -> bool:
        """Check if exchange API keys are set."""
        return bool(self.exchange_api_key and self.exchange_secret_key)

    @property
    def project_root(self) -> Path:
        """Absolute path to project root directory."""
        return Path(__file__).resolve().parent.parent


# Singleton instance
settings = Settings()
