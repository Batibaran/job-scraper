import json
import logging
import threading
from pathlib import Path
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


class InMemoryDB:
    """Thread-safe in-memory database for job storage."""
    
    def __init__(self) -> None:
        self._jobs: Dict[str, Dict] = {}
        self._lock = threading.Lock()
        
    def save_jobs(self, jobs: List[Dict]) -> int:
        """
        Upsert jobs by jobId.
        Returns number of new inserts (not updates).
        """
        new_inserts = 0
        
        with self._lock:
            for job in jobs:
                job_id = job.get('jobId')
                if not job_id:
                    logger.warning(f"Skipping job without jobId: {job}")
                    continue
                    
                is_new = job_id not in self._jobs
                self._jobs[job_id] = job.copy()
                
                if is_new:
                    new_inserts += 1
                    
        logger.info(f"Saved {len(jobs)} jobs, {new_inserts} new inserts")
        return new_inserts

    def get_job(self, job_id: str) -> Optional[Dict]:
        """Get job by ID."""
        with self._lock:
            return self._jobs.get(job_id)
        
    def count(self) -> int:
        """Total number of jobs stored."""
        with self._lock:
            return len(self._jobs)
        
    def clear(self) -> None:
        """Clear all stored jobs."""
        with self._lock:
            self._jobs.clear()
        logger.info("Cleared all jobs from database")

    def save_to_file(self, filepath: Path) -> None:
        """Save all jobs to a JSON file."""
        try:
            with self._lock:
                jobs_list = list(self._jobs.values())
            
            filepath.parent.mkdir(parents=True, exist_ok=True)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(jobs_list, f, indent=2, ensure_ascii=False)
                
            logger.info(f"Saved {len(jobs_list)} jobs to {filepath}")
            
        except Exception as e:
            logger.error(f"Failed to save jobs to file {filepath}: {e}")
            raise

    def load_from_file(self, filepath: Path) -> None:
        """Load jobs from a JSON file."""
        try:
            if not filepath.exists():
                logger.warning(f"File {filepath} does not exist, starting with empty database")
                return
                
            with open(filepath, 'r', encoding='utf-8') as f:
                jobs_list = json.load(f)
                
            self.clear()
            self.save_jobs(jobs_list)
            
            logger.info(f"Loaded {len(jobs_list)} jobs from {filepath}")
            
        except Exception as e:
            logger.error(f"Failed to load jobs from file {filepath}: {e}")
            raise
            
    def get_all_jobs(self) -> List[Dict]:
        """Get all jobs as a list."""
        with self._lock:
            return list(self._jobs.values())
        
    def get_summary_stats(self) -> Dict[str, int]:
        """Get summary statistics about stored jobs."""
        with self._lock:
            total_jobs = len(self._jobs)
            total_companies = len(set(job.get('company', '') for job in self._jobs.values()))
            
            total_applicants = 0
            for job in self._jobs.values():
                applicants = job.get('applicants', 0)
                if isinstance(applicants, int):
                    total_applicants += applicants
                elif isinstance(applicants, list):
                    total_applicants += len(applicants)
                elif applicants is None:
                    pass
                else:
                    logger.warning(f"Unexpected applicants format in job {job.get('jobId')}: {type(applicants)}")
        
        return {
            'total_companies': total_companies,
            'total_jobs': total_jobs, 
            'total_applicants': total_applicants
        }