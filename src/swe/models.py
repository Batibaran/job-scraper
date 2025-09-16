"""Data models for job scraper using Pydantic for validation."""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Union
from datetime import datetime
import re


class Job(BaseModel):
    """Model for a job posting."""
    jobId: str = Field(..., description="Unique job identifier")
    title: str = Field(..., description="Job title")
    company: str = Field(..., description="Company name")
    location: Optional[str] = Field(None, description="Job location")
    applicants: Optional[int] = Field(None, description="Number of applicants")
    postedDate: Optional[Union[str, int]] = Field(None, description="Posted date")
    extra_fields: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional API metadata beyond core fields")
    
    @field_validator('jobId')
    @classmethod
    def jobid_must_not_be_empty(cls, v):
        if not v or not v.strip():
            return 'unknown'
        return v.strip()
    
    @field_validator('title')
    @classmethod
    def title_must_not_be_empty(cls, v):
        if v is None:
            return 'Untitled Position'
        if not v or not v.strip():
            return 'Untitled Position'
        return v.strip()
    
    @field_validator('company')
    @classmethod
    def company_must_not_be_empty(cls, v):
        if not v or not v.strip():
            return 'Unknown Company'
        return v.strip()
    
    @field_validator('applicants')
    @classmethod
    def validate_applicants(cls, v):
        if v is not None and v < 0:
            raise ValueError('applicants count cannot be negative')
        return v
    
    @field_validator('postedDate')
    @classmethod
    def normalize_posted_date(cls, v):
        """Normalize various date formats to ISO format or None."""
        if v is None:
            return None
        
        if isinstance(v, str):
            v = v.strip()
            if not v or v.lower() in ['not available', 'nat', 'n/a', 'null']:
                return None
        
        return v


class JobsResponse(BaseModel):
    """Model for the /jobs API response."""
    jobs: List[Dict[str, Any]] = Field(default_factory=list, description="List of job dictionaries")
    nextPageToken: Optional[str] = Field(None, description="Token for next page of results")


class CompaniesResponse(BaseModel):
    """Model for the /companies API response."""
    companies: List[str] = Field(..., description="List of company names")


class ScrapingStats(BaseModel):
    """Model for tracking scraping statistics."""
    total_companies: int = 0
    total_jobs: int = 0
    total_applicants: int = 0
    total_requests: int = 0
    total_time_seconds: float = 0.0