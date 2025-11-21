import requests
import json
import time

def scrape_edit_requests():
    base_url = "https://grokipedia.com/api/list-edit-requests"
    offset = 0
    limit = 1000
    all_edit_requests = []
    
    while True:
        params = {
            "limit": limit,
            "includeCounts": "true",
            "offset": offset,
            "status": ["EDIT_REQUEST_STATUS_APPROVED", "EDIT_REQUEST_STATUS_IMPLEMENTED"]
        }
        
        try:
            print(f"Fetching data with offset {offset}...")
            response = requests.get(base_url, params=params)
            response.raise_for_status()
            
            data = response.json()
            
            if 'editRequests' in data and data['editRequests']:
                new_requests = data['editRequests']
                count = len(new_requests)
                print(f"Retrieved {count} requests.")
                
                all_edit_requests.extend(new_requests)
                offset += count
                
                # Be polite to the API
                time.sleep(1)
            else:
                print("No more edit requests found. Stopping.")
                break
                
        except requests.exceptions.RequestException as e:
            print(f"Error fetching data: {e}")
            break
        except json.JSONDecodeError:
            print("Error decoding JSON response")
            break
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            break

    # Save all data
    if all_edit_requests:
        output_file = 'data/all_approved_edits.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump({"editRequests": all_edit_requests}, f, indent=2)
        print(f"\nTotal {len(all_edit_requests)} requests saved to {output_file}")
    else:
        print("No data collected.")

if __name__ == "__main__":
    scrape_edit_requests()
