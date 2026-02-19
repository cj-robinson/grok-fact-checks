import json
import csv
import argparse
import os
from urllib.parse import urlparse
from datetime import datetime

def parse_args():
    parser = argparse.ArgumentParser(description='Convert Grok edit requests JSON to CSV')
    parser.add_argument('-i', '--input', required=True, help='Input JSON file path')
    parser.add_argument('-o', '--output', help='Output CSV file path (default: input name with .csv extension)')
    return parser.parse_args()

def timestamp_to_datetime(ts):
    """Convert Unix timestamp string to readable datetime"""
    if ts and str(ts).isdigit() and int(ts) > 0:
        try:
            return datetime.fromtimestamp(int(ts)).strftime('%Y-%m-%d %H:%M:%S')
        except (ValueError, OSError):
            return ''
    return ''

def main():
    args = parse_args()
    
    # Determine output path
    if args.output:
        output_path = args.output
    else:
        base_name = os.path.splitext(args.input)[0]
        output_path = f"{base_name}.csv"
    
    with open(args.input, 'r') as f:
        data = json.load(f)

    fieldnames = [
        'id',
        'slug',
        'status',
        'type',
        'userId',
        'summary',
        'sectionTitle',
        'originalContent',
        'proposedContent',
        'editStartHeader',
        'editEndHeader',
        'createdAt',
        'createdAt_readable',
        'updatedAt',
        'updatedAt_readable',
        'reviewedBy',
        'reviewedAt',
        'reviewedAt_readable',
        'reviewReason',
        'upvoteCount',
        'downvoteCount',
        'userVote',
        'evidence_url',
        'evidence_domain',
    ]

    with open(output_path, 'w', newline='') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        
        for request in data.get('editRequests', []):
            base_row = {
                'id': request.get('id', ''),
                'slug': request.get('slug', ''),
                'status': request.get('status', ''),
                'type': request.get('type', ''),
                'userId': request.get('userId', ''),
                'summary': request.get('summary', ''),
                'sectionTitle': request.get('sectionTitle', ''),
                'originalContent': request.get('originalContent', ''),
                'proposedContent': request.get('proposedContent', ''),
                'editStartHeader': request.get('editStartHeader', ''),
                'editEndHeader': request.get('editEndHeader', ''),
                'createdAt': request.get('createdAt', ''),
                'createdAt_readable': timestamp_to_datetime(request.get('createdAt')),
                'updatedAt': request.get('updatedAt', ''),
                'updatedAt_readable': timestamp_to_datetime(request.get('updatedAt')),
                'reviewedBy': request.get('reviewedBy', ''),
                'reviewedAt': request.get('reviewedAt', ''),
                'reviewedAt_readable': timestamp_to_datetime(request.get('reviewedAt')),
                'reviewReason': request.get('reviewReason', ''),
                'upvoteCount': request.get('upvoteCount', 0),
                'downvoteCount': request.get('downvoteCount', 0),
                'userVote': request.get('userVote', ''),
                'evidence_url': '',
                'evidence_domain': '',
            }
            
            evidence_list = request.get('supportingEvidence', [])
            if evidence_list:
                for evidence in evidence_list:
                    url = evidence.get('url', '')
                    domain = urlparse(url).netloc if url else ''
                    row = base_row.copy()
                    row['evidence_url'] = url
                    row['evidence_domain'] = domain
                    writer.writerow(row)
            else:
                writer.writerow(base_row)
    
    print(f"Wrote {output_path}")

if __name__ == '__main__':
    main()

