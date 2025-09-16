import time
import logging
from pathlib import Path
from typing import List
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

from src.swe.config import load_config
from src.swe.api_client import fetch_company_list
from src.swe.processor import process_company
from src.swe.db import InMemoryDB


# Configure logging to be cleaner for threading
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Suppress tqdm's default output to avoid conflicts with progress bars
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('requests').setLevel(logging.WARNING)


def main():
    """Main scraper function that orchestrates the entire data collection process."""
    logger.info("=== Job Scraper Starting ===")
    start_time = time.time()
    
    config = load_config()
    base_url = config['api']['url']
    
    db = InMemoryDB()
    
    try:
        companies_to_process = fetch_company_list(base_url)
    except Exception as e:
        logger.error(f"Failed to fetch company list after all retries: {e}")
        logger.error("Cannot proceed without company list. Exiting.")
        return
    
    if not companies_to_process:
        logger.warning("No companies to process. Exiting.")
        return

    # Apply company limit if configured for testing
    max_companies = config.get('scraper', {}).get('max_companies')
    if max_companies is not None and max_companies > 0:
        original_count = len(companies_to_process)
        companies_to_process = companies_to_process[:max_companies]
        logger.info(f"Limited to {len(companies_to_process)} companies for testing "
                   f"(out of {original_count} available)")
    
    # Get worker count from configuration
    worker_count = config.get('scraper', {}).get('worker_count', 50)
    logger.info(f"Starting processing with {worker_count} workers for {len(companies_to_process)} companies")
    
    total_requests = 0
    successful_companies = 0
    failed_companies = 0
    failed_companies_list = []
    
    # Use ThreadPoolExecutor for concurrent processing with tqdm progress tracking
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_to_company = {
            executor.submit(process_company, company, db, base_url): company 
            for company in companies_to_process
        }
        
        # Create progress bar
        with tqdm(
            total=len(companies_to_process),
            desc="Processing companies",
            unit="company",
            ncols=100,
            bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]"
        ) as pbar:
            
            for future in as_completed(future_to_company):
                company = future_to_company[future]
                
                try:
                    result = future.result()
                    total_requests += result.get('requests_made', 0)
                    
                    if result['success']:
                        successful_companies += 1
                        jobs_count = result['jobs_processed']
                        new_jobs = result['new_jobs']
                        pbar.set_postfix_str(f"✓ {company}: {jobs_count} jobs ({new_jobs} new)")
                    else:
                        failed_companies += 1
                        failed_companies_list.append(company)
                        error_msg = result.get('error', 'Unknown error')
                        pbar.set_postfix_str(f"✗ {company}: {error_msg}")
                        
                except Exception as e:
                    failed_companies += 1
                    failed_companies_list.append(company)
                    pbar.set_postfix_str(f"✗ {company}: Unexpected error: {str(e)}")
                
                pbar.update(1)
    
    # Log final results
    logger.info(f"Processing completed: {successful_companies} successful, {failed_companies} failed")
    if failed_companies_list:
        logger.warning(f"Failed companies: {', '.join(failed_companies_list)}")
    
    output_file = Path("jobs_data.json")
    db.save_to_file(output_file)
    
    stats = db.get_summary_stats()
    
    logger.info("\n" + "="*25 + " Results Summary " + "="*25)
    logger.info(f"Total number of companies processed: {stats['total_companies']}")
    logger.info(f"Total jobs stored: {stats['total_jobs']}")
    logger.info(f"Total applicants counted: {stats['total_applicants']}")
    logger.info(f"Total API requests made: {total_requests}")
    logger.info(f"Successful companies: {successful_companies}")
    logger.info(f"Failed companies: {failed_companies}")
    logger.info(f"Total time taken: {time.time() - start_time:.2f}s")
    logger.info(f"Data saved to: {output_file.absolute()}")
    logger.info("="*70)

if __name__ == "__main__":
    main()
    