"""Data normalization utilities for job scraper."""

import logging
import re
from datetime import datetime
from typing import Dict, Any, Union, Optional

from .models import Job

logger = logging.getLogger(__name__)


def normalize_date(date_value: Union[str, int, None]) -> Optional[str]:
    """
    Normalize various date formats to ISO format string or None.
    
    Handles:
    - Unix timestamps (integers)
    - ISO format strings
    - Various date string formats
    - Invalid values ("Not Available", "NaT", "", null)
    """
    if date_value is None:
        return None
    
    if isinstance(date_value, str):
        date_value = date_value.strip()
        
        if not date_value or date_value.lower() in ['not available', 'nat', 'n/a', 'null']:
            return None
        
        try:
            # ISO format (with or without timezone)
            if re.match(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', date_value):
                dt = datetime.fromisoformat(date_value.replace('Z', '+00:00'))
                return dt.isoformat()
            
            if re.match(r'\w{3}, \d{2} \w{3} \d{4}', date_value):  # RFC format
                dt = datetime.strptime(date_value, "%a, %d %b %Y %H:%M:%S %z")
                return dt.isoformat()
            
            date_formats = [
                "%Y-%m-%d",  # 2025-04-04
                "%m/%d/%Y",  # 07/25/2025
                "%d/%m/%Y",  # 25/07/2025
                "%B %d, %Y",  # January 01, 2025
                "%b %d, %Y",  # Jan 01, 2025
                "%B %d, %Y",  # April 08, 2025
                "%m/%d/%Y",   # 01/05/2025
                "%m-%d-%Y",   # 01-05-2025
            ]
            
            for fmt in date_formats:
                try:
                    dt = datetime.strptime(date_value, fmt)
                    return dt.date().isoformat()
                except ValueError:
                    continue
                    
        except Exception as e:
            logger.debug(f"Could not parse date '{date_value}': {e}")
            
    elif isinstance(date_value, int):
        try:
            if date_value > 1e10:  # Milliseconds timestamp
                dt = datetime.fromtimestamp(date_value / 1000)
            else:  # Seconds timestamp
                dt = datetime.fromtimestamp(date_value)
            return dt.isoformat()
        except (ValueError, OSError) as e:
            logger.debug(f"Could not parse timestamp '{date_value}': {e}")
    
    logger.debug(f"Could not normalize date '{date_value}', keeping as-is")
    return str(date_value) if date_value is not None else None


def normalize_location(location_value: Union[str, Dict[str, Any], None]) -> Optional[str]:
    """
    Normalize location field to a consistent string format.
    
    Handles:
    - String locations: "Atlanta, GA" -> "Atlanta, GA"
    - Object locations: {"city": "San Diego", "state": "CA"} -> "San Diego, CA"
    - Partial objects: {"city": "Berlin"} -> "Berlin"
    - null values -> None
    """
    if location_value is None:
        return None
    
    if isinstance(location_value, str):
        return location_value.strip() if location_value.strip() else None
    
    if isinstance(location_value, dict):
        parts = []
        
        if 'city' in location_value and location_value['city']:
            parts.append(str(location_value['city']).strip())
        
        if 'state' in location_value and location_value['state']:
            state = str(location_value['state']).strip()
            if state:
                parts.append(state)
        
        elif 'country' in location_value and location_value['country']:  # Avoid "City, State, Country"
            country = str(location_value['country']).strip()
            if country:
                parts.append(country)
        
        if parts:
            return ', '.join(parts)
    
    return None


def normalize_job_data(job: Dict[str, Any], company_name: str) -> Dict[str, Any]:
    """Normalize and validate job data using Pydantic model."""
    core_fields = {'jobId', 'jobTitle', 'location', 'applicants', 'postedDate'}
    
    normalized = {
        'jobId': job.get('jobId'),
        'title': job.get('jobTitle'),  # API uses 'jobTitle', not 'title'
        'company': company_name,
        'location': normalize_location(job.get('location')),
        'applicants': job.get('applicants'),
        'postedDate': normalize_date(job.get('postedDate'))
    }
    
    extra_fields = {k: v for k, v in job.items() if k not in core_fields}
    normalized['extra_fields'] = extra_fields
    
    if not normalized.get('jobId'):
        normalized['jobId'] = 'unknown'
    
    if not normalized.get('title'):
        job_id = normalized.get('jobId', 'unknown')
        normalized['title'] = f'Position {job_id.split("-")[-1]}' if '-' in job_id else 'Untitled Position'
    
    if not normalized.get('company'):
        normalized['company'] = company_name or 'Unknown Company'
    
    try:
        validated_job = Job(**normalized)
        return validated_job.model_dump()
    except Exception as e:
        logger.warning(f"Failed to validate job {normalized.get('jobId', 'unknown')}: {e}")
        return normalized
