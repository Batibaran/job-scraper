"""Company processing logic for job scraper."""

import logging
from typing import Dict, Any

from .api_client import APIClient
from .normalization import normalize_job_data
from .db import InMemoryDB

logger = logging.getLogger(__name__)


def process_company(company: str, db: InMemoryDB, base_url: str) -> Dict[str, Any]:
    """
    Process a single company: fetch jobs, normalize them, and save to database.
    Returns processing statistics for this company.
    """
    try:
        client = APIClient(base_url)
        company_jobs = client.fetch_company_jobs(company)
        
        normalized_jobs = []
        for job in company_jobs:
            normalized_job = normalize_job_data(job, company)
            normalized_jobs.append(normalized_job)
        
        if normalized_jobs:
            new_inserts = db.save_jobs(normalized_jobs)
            return {
                'company': company,
                'jobs_processed': len(normalized_jobs),
                'new_jobs': new_inserts,
                'requests_made': client.request_count,
                'success': True
            }
        else:
            return {
                'company': company,
                'jobs_processed': 0,
                'new_jobs': 0,
                'requests_made': client.request_count,
                'success': True
            }
    except Exception as e:
        return {
            'company': company,
            'jobs_processed': 0,
            'new_jobs': 0,
            'requests_made': 0,
            'success': False,
            'error': str(e)
        }
