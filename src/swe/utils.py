"""Utility functions and decorators for job scraper."""

import logging
import random
import time
from functools import wraps
from typing import Callable, TypeVar
import requests

logger = logging.getLogger(__name__)

T = TypeVar('T')


def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_multiplier: float = 2.0,
    jitter: bool = True
):
    """
    Decorator that retries a function with exponential backoff.
    
    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay between retries in seconds
        max_delay: Maximum delay between retries in seconds
        backoff_multiplier: Multiplier for exponential backoff
        jitter: Whether to add random jitter to prevent thundering herd
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except (
                    requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                    requests.exceptions.HTTPError,
                    requests.exceptions.RequestException
                ) as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        break
                    
                    if isinstance(e, requests.exceptions.HTTPError):
                        status_code = e.response.status_code
                        if not (status_code >= 500 or status_code == 429):
                            logger.warning(f"Non-retryable HTTP error {status_code}: {e}")
                            break
                    
                    delay = min(base_delay * (backoff_multiplier ** attempt), max_delay)
                    
                    if jitter:
                        delay *= (0.5 + random.random() / 2)
                    
                    logger.warning(f"Request failed (attempt {attempt + 1}/{max_retries + 1}): {e}")
                    logger.info(f"Retrying in {delay:.2f} seconds...")
                    time.sleep(delay)
                except Exception as e:
                    logger.error(f"Unexpected error (not retrying): {e}")
                    raise
            
            logger.error(f"All {max_retries + 1} attempts failed. Last error: {last_exception}")
            raise last_exception
        
        return wrapper
    return decorator
