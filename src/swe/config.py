"""Configuration management for job scraper."""

import logging
import yaml
from typing import Dict, Any

logger = logging.getLogger(__name__)


def load_config(config_path: str = "config.yaml") -> Dict[str, Any]:
    """Load configuration from YAML file."""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        logger.warning(f"Config file {config_path} not found. Using defaults.")
        return {
            'api': {'url': 'http://127.0.0.1:5005'},
            'scraper': {'worker_count': 50, 'max_companies': None}
        }
    except Exception as e:
        logger.error(f"Error loading config: {e}. Using defaults.")
        return {
            'api': {'url': 'http://127.0.0.1:5005'},
            'scraper': {'worker_count': 50, 'max_companies': None}
        }
