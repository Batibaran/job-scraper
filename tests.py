import pytest
import unittest.mock as mock
from unittest.mock import patch, MagicMock
import requests
from datetime import datetime
from src.swe.db import InMemoryDB
from src.swe.normalization import normalize_date, normalize_location, normalize_job_data
from src.swe.models import Job, JobsResponse, CompaniesResponse
from src.swe.api_client import APIClient, fetch_company_list
from src.swe.processor import process_company
from src.swe.utils import retry_with_backoff

# --- Provided Example Test ---

def test_database_save_and_upsert():
    """
    A working test to demonstrate the expected behavior of the InMemoryDB.
    This shows how to test the provided database component.
    """
    db = InMemoryDB()
    
    # 1. Initial save should insert two new jobs
    initial_jobs = [
        {"jobId": "TEST-001", "title": "Software Engineer"},
        {"jobId": "TEST-002", "title": "Data Scientist"}
    ]
    added_count = db.save_jobs(initial_jobs)
    
    assert added_count == 2, "Should return the count of newly inserted jobs."
    assert db.count() == 2, "Database should contain two jobs after initial save."
    
    # 2. A second save with an existing ID should be an update (upsert)
    updated_jobs = [
        {"jobId": "TEST-001", "title": "Senior Software Engineer"}
    ]
    added_count_after_update = db.save_jobs(updated_jobs)

    assert added_count_after_update == 0, "Should return 0 as no new jobs were inserted."
    assert db.count() == 2, "Database count should remain 2 after an update."
    
    # 3. Verify that the job was actually updated
    updated_job = db.get_job("TEST-001")
    assert updated_job is not None, "Job should still exist after update."
    assert updated_job["title"] == "Senior Software Engineer", "Job title should have been updated."


# --- Candidate-Implemented Tests ---

# --- Data Normalization Tests ---

def test_normalize_date_unix_timestamps():
    """Test normalization of Unix timestamps."""
    timestamp_sec = 1735689600  # 2025-01-01 00:00:00
    result = normalize_date(timestamp_sec)
    assert result is not None
    assert "2025-01-01" in result
    
    timestamp_ms = 1735689600000  # Same date in milliseconds
    result = normalize_date(timestamp_ms)
    assert result is not None
    assert "2025-01-01" in result


def test_normalize_date_iso_formats():
    """Test normalization of ISO date formats."""
    iso_date = "2025-01-01T12:00:00Z"
    result = normalize_date(iso_date)
    assert result is not None
    assert "2025-01-01" in result
    
    iso_date = "2025-01-01T12:00:00"
    result = normalize_date(iso_date)
    assert result is not None
    assert "2025-01-01" in result


def test_normalize_date_various_string_formats():
    """Test normalization of various date string formats."""
    test_cases = [
        ("2025-01-01", "2025-01-01"),
        ("01/01/2025", "2025-01-01"),
        ("January 01, 2025", "2025-01-01"),
        ("Jan 01, 2025", "2025-01-01"),
    ]
    
    for input_date, expected_date in test_cases:
        result = normalize_date(input_date)
        assert result == expected_date, f"Failed for {input_date}"


def test_normalize_date_invalid_values():
    """Test normalization of invalid date values."""
    invalid_values = [None, "", "Not Available", "NaT", "n/a", "null"]
    
    for invalid_value in invalid_values:
        result = normalize_date(invalid_value)
        assert result is None, f"Should return None for {invalid_value}"


def test_normalize_location_string_format():
    """Test normalization of string location formats."""
    location = "San Francisco, CA"
    result = normalize_location(location)
    assert result == "San Francisco, CA"
    
    result = normalize_location("")
    assert result is None
    
    result = normalize_location(None)
    assert result is None


def test_normalize_location_object_format():
    """Test normalization of object location formats."""
    location = {"city": "San Diego", "state": "CA"}
    result = normalize_location(location)
    assert result == "San Diego, CA"
    
    location = {"city": "Berlin"}
    result = normalize_location(location)
    assert result == "Berlin"
    
    location = {"city": "London", "country": "UK"}
    result = normalize_location(location)
    assert result == "London, UK"
    
    location = {}
    result = normalize_location(location)
    assert result is None


def test_normalize_job_data_complete():
    """Test normalization of complete job data."""
    job_data = {
        "jobId": "TEST-001",
        "jobTitle": "Software Engineer",
        "location": "Atlanta, GA",
        "applicants": 25,
        "postedDate": "2025-01-01"
    }
    
    result = normalize_job_data(job_data, "TechCorp")
    
    assert result["jobId"] == "TEST-001"
    assert result["title"] == "Software Engineer"
    assert result["company"] == "TechCorp"
    assert result["location"] == "Atlanta, GA"
    assert result["applicants"] == 25
    assert result["postedDate"] == "2025-01-01"


def test_normalize_job_data_missing_fields():
    """Test normalization of job data with missing fields."""
    job_data = {"jobId": "", "jobTitle": None}
    
    result = normalize_job_data(job_data, "TechCorp")
    
    assert result["jobId"] == "unknown"
    assert result["title"] == "Untitled Position"  # jobId="unknown" has no hyphen -> "Untitled Position"
    assert result["company"] == "TechCorp"


# --- Job Model Validation Tests ---

def test_job_model_validation_valid_data():
    """Test Job model with valid data."""
    job_data = {
        "jobId": "TEST-001",
        "title": "Software Engineer",
        "company": "TechCorp",
        "location": "San Francisco, CA",
        "applicants": 50,
        "postedDate": "2025-01-01"
    }
    
    job = Job(**job_data)
    assert job.jobId == "TEST-001"
    assert job.title == "Software Engineer"
    assert job.company == "TechCorp"


def test_job_model_validation_empty_required_fields():
    """Test Job model with empty required fields."""
    job_data = {
        "jobId": "",
        "title": "",
        "company": ""
    }
    
    job = Job(**job_data)
    # Validators should provide fallback values
    assert job.jobId == "unknown"
    assert job.title == "Untitled Position"
    assert job.company == "Unknown Company"


def test_job_model_validation_negative_applicants():
    """Test Job model with negative applicants count."""
    job_data = {
        "jobId": "TEST-001",
        "title": "Engineer",
        "company": "TechCorp",
        "applicants": -5
    }
    
    with pytest.raises(ValueError, match="applicants count cannot be negative"):
        Job(**job_data)


# --- API Client Error Handling Tests ---

def test_api_client_http_error_handling():
    """Test API client handling of various HTTP error codes."""
    client = APIClient("http://localhost:8000")
    
    with patch('requests.get') as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=mock_response)
        mock_get.return_value = mock_response
        
        jobs = client.fetch_company_jobs("NonExistentCompany")
        assert jobs == []


def test_api_client_rate_limit_handling():
    """Test API client handling of rate limiting (429)."""
    client = APIClient("http://localhost:8000")
    
    with patch('requests.get') as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=mock_response)
        mock_get.return_value = mock_response
        
        jobs = client.fetch_company_jobs("TestCompany")
        assert jobs == []
        assert mock_get.call_count > 1  # Should retry on 429


def test_api_client_server_error_handling():
    """Test API client handling of server errors (500)."""
    client = APIClient("http://localhost:8000")
    
    with patch('requests.get') as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=mock_response)
        mock_get.return_value = mock_response
        
        jobs = client.fetch_company_jobs("TestCompany")
        assert jobs == []
        assert mock_get.call_count > 1  # Should retry on 500


def test_api_client_connection_error():
    """Test API client handling of connection errors."""
    client = APIClient("http://localhost:8000")
    
    with patch('requests.get') as mock_get:
        mock_get.side_effect = requests.exceptions.ConnectionError("Connection failed")
        
        jobs = client.fetch_company_jobs("TestCompany")
        assert jobs == []
        assert mock_get.call_count > 1


def test_api_client_timeout_error():
    """Test API client handling of timeout errors."""
    client = APIClient("http://localhost:8000")
    
    with patch('requests.get') as mock_get:
        mock_get.side_effect = requests.exceptions.Timeout("Request timed out")
        
        jobs = client.fetch_company_jobs("TestCompany")
        assert jobs == []
        assert mock_get.call_count > 1


def test_api_client_pagination():
    """Test API client pagination handling."""
    client = APIClient("http://localhost:8000")
    
    # Mock responses for pagination
    page1_response = {
        "jobs": [{"jobId": "1", "jobTitle": "Engineer 1"}],
        "nextPageToken": "token1"
    }
    page2_response = {
        "jobs": [{"jobId": "2", "jobTitle": "Engineer 2"}],
        "nextPageToken": None
    }
    
    with patch('requests.get') as mock_get:
        mock_responses = [MagicMock(), MagicMock()]
        mock_responses[0].json.return_value = page1_response
        mock_responses[1].json.return_value = page2_response
        mock_get.side_effect = mock_responses
        
        jobs = client.fetch_company_jobs("TestCompany")
        
        assert len(jobs) == 2
        assert jobs[0]["jobId"] == "1"
        assert jobs[1]["jobId"] == "2"
        assert mock_get.call_count == 2


def test_api_client_infinite_loop_protection():
    """Test API client protection against infinite pagination loops."""
    client = APIClient("http://localhost:8000")
    
    loop_response = {
        "jobs": [{"jobId": "1", "jobTitle": "Engineer 1"}],
        "nextPageToken": "same_token"  # Always returns same token to trigger loop detection
    }
    
    with patch('requests.get') as mock_get:
        mock_response = MagicMock()
        mock_response.json.return_value = loop_response
        mock_get.return_value = mock_response
        
        jobs = client.fetch_company_jobs("TestCompany")
        
        assert len(jobs) == 2  # Gets first page + one repeat before detection
        assert mock_get.call_count == 2  # Initial + one with repeated token


# --- Retry Logic Tests ---

def test_retry_decorator_success_on_first_try():
    """Test retry decorator when function succeeds on first attempt."""
    @retry_with_backoff(max_retries=3)
    def successful_function():
        return "success"
    
    result = successful_function()
    assert result == "success"


def test_retry_decorator_success_after_retries():
    """Test retry decorator when function succeeds after some retries."""
    call_count = 0
    
    @retry_with_backoff(max_retries=3, base_delay=0.01)
    def eventually_successful_function():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise requests.exceptions.ConnectionError("Temporary failure")
        return "success"
    
    result = eventually_successful_function()
    assert result == "success"
    assert call_count == 3


def test_retry_decorator_exhausts_retries():
    """Test retry decorator when all retries are exhausted."""
    @retry_with_backoff(max_retries=2, base_delay=0.01)
    def always_failing_function():
        raise requests.exceptions.ConnectionError("Always fails")
    
    with pytest.raises(requests.exceptions.ConnectionError):
        always_failing_function()


def test_retry_decorator_non_retryable_error():
    """Test retry decorator with non-retryable errors."""
    @retry_with_backoff(max_retries=3)
    def function_with_non_retryable_error():
        raise ValueError("This should not be retried")
    
    with pytest.raises(ValueError):
        function_with_non_retryable_error()


# --- Company Processing Tests ---

def test_process_company_success():
    """Test successful company processing."""
    mock_db = MagicMock()
    mock_db.save_jobs.return_value = 2
    
    mock_jobs = [
        {"jobId": "1", "jobTitle": "Engineer 1", "applicants": 10},
        {"jobId": "2", "jobTitle": "Engineer 2", "applicants": 15}
    ]
    
    with patch('src.swe.processor.APIClient') as mock_client_class:
        mock_client = MagicMock()
        mock_client.fetch_company_jobs.return_value = mock_jobs
        mock_client.request_count = 1
        mock_client_class.return_value = mock_client
        
        result = process_company("TechCorp", mock_db, "http://localhost:8000")
        
        assert result["success"] is True
        assert result["company"] == "TechCorp"
        assert result["jobs_processed"] == 2
        assert result["new_jobs"] == 2
        assert result["requests_made"] == 1


def test_process_company_api_failure():
    """Test company processing when API fails."""
    mock_db = MagicMock()
    
    with patch('src.swe.processor.APIClient') as mock_client_class:
        mock_client = MagicMock()
        mock_client.fetch_company_jobs.side_effect = requests.exceptions.ConnectionError("API down")
        mock_client_class.return_value = mock_client
        
        result = process_company("TechCorp", mock_db, "http://localhost:8000")
        
        assert result["success"] is False
        assert result["company"] == "TechCorp"
        assert result["jobs_processed"] == 0
        assert result["new_jobs"] == 0
        assert "error" in result


def test_fetch_company_list_success():
    """Test successful company list fetching."""
    expected_companies = ["Company1", "Company2", "Company3"]
    mock_response = {"companies": expected_companies}
    
    with patch('requests.get') as mock_get:
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_response
        mock_get.return_value = mock_resp
        
        companies = fetch_company_list("http://localhost:8000")
        
        assert companies == expected_companies
        mock_get.assert_called_once_with("http://localhost:8000/companies", timeout=10)


def test_fetch_company_list_http_error():
    """Test company list fetching with HTTP errors."""
    with patch('requests.get') as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        http_error = requests.exceptions.HTTPError("404 Not Found")
        http_error.response = mock_resp
        mock_resp.raise_for_status.side_effect = http_error
        mock_get.return_value = mock_resp
        
        with pytest.raises(requests.exceptions.HTTPError):
            fetch_company_list("http://localhost:8000")