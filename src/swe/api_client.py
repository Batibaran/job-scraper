"""API client for job scraper."""

import logging
import requests
from typing import List, Dict, Any
from tqdm import tqdm

from .utils import retry_with_backoff

logger = logging.getLogger(__name__)


class APIClient:
    """Client for interacting with the job API."""
    
    def __init__(self, base_url: str):
        self.base_url = base_url
        self._request_count = 0

    @retry_with_backoff(max_retries=3, base_delay=1.0, jitter=True)
    def _fetch_jobs_page(self, company: str, page_token: str = None) -> Dict[str, Any]:
        """Fetches a single page of job listings for a company."""
        params = {"company": company}
        if page_token:
            params["pageToken"] = page_token
        
        response = requests.get(f"{self.base_url}/jobs", params=params, timeout=30)
        self._request_count += 1
        response.raise_for_status()
        
        return response.json()

    def fetch_company_jobs(self, company: str) -> List[Dict[str, Any]]:
        """Fetches all job listings for a company with pagination and error handling."""
        all_jobs = []
        page_token = None
        page_count = 0
        seen_tokens = set()  # Track seen tokens to detect loops
        
        while True:
            try:
                # Detect repeated tokens (infinite loop protection)
                if page_token and page_token in seen_tokens:
                    logger.warning(f"Infinite loop detected for {company} - stopping pagination")
                    break
                
                if page_token:
                    seen_tokens.add(page_token)
                
                data = self._fetch_jobs_page(company, page_token)
                page_count += 1
                
                jobs = data.get("jobs", [])
                all_jobs.extend(jobs)
                
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
                
            except Exception as e:
                logger.error(f"Failed to fetch jobs for {company}: {e}")
                break
        
        return all_jobs

    @property
    def request_count(self) -> int:
        """Return the number of API requests made."""
        return self._request_count


@retry_with_backoff(max_retries=3, base_delay=1.0, jitter=True)
def fetch_company_list(base_url: str) -> List[str]:
    """Fetches the list of companies from the API with retry logic."""
    logger.info("Fetching company list from API...")
    
    response = requests.get(f"{base_url}/companies", timeout=10)
    response.raise_for_status()
    
    data = response.json()
    companies = data.get("companies", [])
    logger.info(f"Found {len(companies)} companies to process")
    return companies
