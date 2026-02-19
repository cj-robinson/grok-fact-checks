import requests
import json
import time
import argparse
from datetime import datetime
import random

# Backoff and retry settings
MAX_RETRIES = 8
INITIAL_BACKOFF = 5  # seconds
MAX_BACKOFF = 300  # seconds (5 minutes)
BACKOFF_MULTIPLIER = 2

# Adaptive limit settings
DEFAULT_LIMIT = 200
MIN_LIMIT = 2
LIMIT_RECOVERY_THRESHOLD = 5  # successful requests before trying to increase limit

# Error patterns that suggest we should reduce the limit
DATA_LIMIT_ERRORS = [
    'limit exceeded',
    'too large',
    'payload too large', 
    'response too large',
    'timeout',
    'content length',
    '413',  # Payload Too Large
    '500',  # Internal Server Error (often from large queries)
    '502',  # Bad Gateway (often from large responses)
    '504',  # Gateway Timeout
]


def is_data_limit_error(error_msg):
    """Check if the error suggests we should reduce the page size"""
    error_lower = str(error_msg).lower()
    return any(pattern in error_lower for pattern in DATA_LIMIT_ERRORS)


def scrape_edit_requests(start_offset=0):
    base_url = "https://grokipedia.com/api/list-edit-requests"
    offset = start_offset
    limit = DEFAULT_LIMIT
    all_edit_requests = []
    consecutive_successes = 0
    
    while True:
        params = {
            "limit": limit,
            "includeCounts": "true",
            "offset": offset
        }
        
        retries = 0
        backoff = INITIAL_BACKOFF
        success = False
        
        while retries < MAX_RETRIES and not success:
            try:
                print(f"Fetching offset {offset}, limit {limit}... (attempt {retries + 1})")
                response = requests.get(base_url, params=params, timeout=30)
                response.raise_for_status()
                
                data = response.json()
                
                if 'editRequests' in data and data['editRequests']:
                    new_requests = data['editRequests']
                    count = len(new_requests)
                    print(f"✓ Retrieved {count} requests. Total: {len(all_edit_requests) + count}")
                    
                    all_edit_requests.extend(new_requests)
                    offset += count
                    success = True
                    consecutive_successes += 1
                    
                    # Try to recover limit after several successes
                    if limit < DEFAULT_LIMIT and consecutive_successes >= LIMIT_RECOVERY_THRESHOLD:
                        new_limit = min(limit * 2, DEFAULT_LIMIT)
                        print(f"↑ Increasing limit from {limit} to {new_limit} after {consecutive_successes} successes")
                        limit = new_limit
                        consecutive_successes = 0
                    
                    # Be polite to the API
                    time.sleep(random.uniform(2, 5))
                else:
                    print("No more edit requests found. Stopping.")
                    success = True  # Exit the retry loop
                    break
                    
            except (requests.exceptions.RequestException, json.JSONDecodeError) as e:
                error_msg = str(e)
                print(f"✗ Error: {error_msg}")
                consecutive_successes = 0
                
                retries += 1
                if retries < MAX_RETRIES:
                    print(f"⏳ Backing off for {backoff}s before retry {retries + 1}/{MAX_RETRIES}...")
                    time.sleep(backoff)
                    backoff = min(backoff * BACKOFF_MULTIPLIER, MAX_BACKOFF)
                    
            except Exception as e:
                print(f"✗ Unexpected error: {e}")
                consecutive_successes = 0
                retries += 1
                if retries < MAX_RETRIES:
                    print(f"⏳ Backing off for {backoff}s before retry {retries + 1}/{MAX_RETRIES}...")
                    time.sleep(backoff)
                    backoff = min(backoff * BACKOFF_MULTIPLIER, MAX_BACKOFF)
        
        # If time-based backoffs failed, try reducing limit as last resort
        if not success and limit > MIN_LIMIT:
            print(f"\n⏳ Time backoffs exhausted. Trying smaller page sizes...")
            while limit > MIN_LIMIT and not success:
                new_limit = max(limit // 2, MIN_LIMIT)
                print(f"↓ Reducing limit from {limit} to {new_limit}")
                limit = new_limit
                params["limit"] = limit
                
                try:
                    time.sleep(5)
                    print(f"Fetching offset {offset}, limit {limit}...")
                    response = requests.get(base_url, params=params, timeout=30)
                    response.raise_for_status()
                    data = response.json()
                    
                    if 'editRequests' in data and data['editRequests']:
                        new_requests = data['editRequests']
                        count = len(new_requests)
                        print(f"✓ Retrieved {count} requests. Total: {len(all_edit_requests) + count}")
                        all_edit_requests.extend(new_requests)
                        offset += count
                        success = True
                        consecutive_successes = 1
                    else:
                        print("No more edit requests found. Stopping.")
                        success = True
                        break
                except Exception as e:
                    print(f"✗ Error at limit {limit}: {e}")
        
        if not success:
            print(f"\n⚠ Failed after {MAX_RETRIES} retries at offset {offset}. Saving progress...")
            break

    # Save all data
    if all_edit_requests:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = f'data/all_edits_{timestamp}.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump({"editRequests": all_edit_requests}, f, indent=2)
        print(f"\n✓ Total {len(all_edit_requests)} requests saved to {output_file}")
        print(f"  Last offset: {offset} (use --start-offset {offset} to resume)")
    else:
        print("No data collected.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape edit requests from Grokipedia")
    parser.add_argument("--start-offset", type=int, default=0, help="Starting offset for pagination")
    args = parser.parse_args()
    scrape_edit_requests(start_offset=args.start_offset)
