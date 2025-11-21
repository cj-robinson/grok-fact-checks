import json
import csv
from urllib.parse import urlparse

with open('data/all_edit_requests.json', 'r') as f:
    data = json.load(f)

with open('data/analysis_output.csv', 'w', newline='') as csvfile:
    fieldnames = ['slug', 'id', 'domain']
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
    writer.writeheader()
    
    for request in data.get('editRequests', []):
        slug = request.get('slug')
        req_id = request.get('id')
        found_domain = False
        for evidence in request.get('supportingEvidence', []):
            url = evidence.get('url')
            if url:
                domain = urlparse(url).netloc
                writer.writerow({'slug': slug, 'id': req_id, 'domain': domain})
                found_domain = True
        
        if not found_domain:
            writer.writerow({'slug': slug, 'id': req_id, 'domain': ''})

