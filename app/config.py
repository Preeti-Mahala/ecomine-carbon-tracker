import os
import time
import logging
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "False")

logger = logging.getLogger("ecomine.config")

@dataclass
class AgentConfig:
    model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    mcp_server_port: int = 8090
    max_iterations: int = 3
    pii_redaction_enabled: bool = True
    injection_detection_enabled: bool = True

    # Retry settings for 429 RESOURCE_EXHAUSTED
    retry_max_attempts: int = 5
    retry_initial_delay_s: float = 15.0   # wait 15s before first retry
    retry_backoff_factor: float = 2.0     # doubles each retry: 15→30→60→120s

config = AgentConfig()

def log_model_info():
    logger.info(
        "EcoMine agent using model: %s | "
        "Retry: up to %d attempts, starting at %.0fs backoff",
        config.model,
        config.retry_max_attempts,
        config.retry_initial_delay_s,
    )

log_model_info()
