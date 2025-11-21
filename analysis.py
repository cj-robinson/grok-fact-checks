import json
import csv
from urllib.parse import urlparse

with open('all_edit_requests.json', 'r') as f:
    data = json.load(f)

with open('analysis_output.csv', 'w', newline='') as csvfile:
    writer = csv.writer(csvfile)
    for request in data.get('editRequests', []):
        slug = request.get('slug')
        req_id = request.get('id')
        for evidence in request.get('supportingEvidence', []):
            url = evidence.get('url')
            if url:
                domain = urlparse(url).netloc
                writer.writerow([slug, req_id, domain])

