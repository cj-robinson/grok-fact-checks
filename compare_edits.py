#!/usr/bin/env python3
"""
Compare Grok edit decisions with GPT-5 fact-checking analysis.

This script:
1. Combines all edit JSON files and deduplicates based on 'id'
2. Applies GPT-5 fact-checking with web search (similar to analyze_fact.py)
3. Compares GPT-5's analysis with Grok's edit decisions
4. Outputs comparison results and summary statistics

Usage:
    python compare_edits.py --data-dir data/ --output results/comparison.csv
    python compare_edits.py --data-dir data/ --limit 100 --status IMPLEMENTED

Environment variables required:
    OPENAI_API_KEY - Your OpenAI API key
"""

import argparse
import csv
import json
import os
import sys
import glob
import random
import concurrent.futures
from datetime import datetime
from pathlib import Path
from collections import Counter

try:
    from openai import OpenAI
except ImportError:
    print("Please install openai: pip install openai")
    sys.exit(1)

try:
    from jinja2 import Template
except ImportError:
    print("Please install jinja2: pip install jinja2")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional


# Grokipedia URL template
GROKIPEDIA_URL_TEMPLATE = "https://grokipedia.com/wiki/{slug}"


def load_and_combine_jsons(data_dir: str) -> list:
    """
    Load all edit JSON files from the data directory and combine them.
    Returns a deduplicated list of edits based on 'id'.
    """
    all_edits = {}
    json_files = glob.glob(os.path.join(data_dir, "*.json"))
    
    print(f"Found {len(json_files)} JSON files in {data_dir}")
    
    for json_file in json_files:
        print(f"  Loading: {os.path.basename(json_file)}...")
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Handle both formats: {"editRequests": [...]} or [...]
            edits = data.get("editRequests", data) if isinstance(data, dict) else data
            
            if not isinstance(edits, list):
                print(f"    Warning: Unexpected format in {json_file}, skipping.")
                continue
            
            for edit in edits:
                edit_id = edit.get("id")
                if edit_id:
                    # Keep the most recent version (based on updatedAt)
                    if edit_id in all_edits:
                        existing_updated = int(all_edits[edit_id].get("updatedAt", 0) or 0)
                        new_updated = int(edit.get("updatedAt", 0) or 0)
                        if new_updated > existing_updated:
                            all_edits[edit_id] = edit
                    else:
                        all_edits[edit_id] = edit
            
            print(f"    Loaded {len(edits)} edits (running total: {len(all_edits)} unique)")
        
        except json.JSONDecodeError as e:
            print(f"    Error parsing {json_file}: {e}")
        except Exception as e:
            print(f"    Error loading {json_file}: {e}")
    
    print(f"\nTotal unique edits after deduplication: {len(all_edits)}")
    return list(all_edits.values())


def create_edit_analysis_prompt(edit: dict) -> str:
    """
    Create a prompt for GPT-5 to independently evaluate an edit request.
    GPT does NOT see Grok's decision or reasoning - it makes its own judgment.
    """
    grokipedia_url = GROKIPEDIA_URL_TEMPLATE.format(slug=edit.get("slug", ""))
    
    prompt = f"""You are a wiki editor reviewing an edit request for an encyclopedia article. Your task is to independently decide whether this edit should be IMPLEMENTED or NOT IMPLEMENTED.

## Edit Request Details

**Article:** {edit.get('slug', 'Unknown')}
**Grokipedia URL:** {grokipedia_url}
**Section:** {edit.get('sectionTitle', 'N/A')}
**Edit Type:** {edit.get('type', 'N/A')}

**User's Edit Summary/Proposal:**
{edit.get('summary', 'No summary provided')}

**Original Content (if provided):**
{edit.get('originalContent', 'N/A')}

**Proposed Content (if provided):**
{edit.get('proposedContent', 'N/A')}

## Your Task

1. Use web search to verify any factual claims in the edit request.
2. Evaluate whether this edit improves the article's accuracy, neutrality, and quality.
3. Decide whether this edit should be implemented or not.

## Criteria for Implementation
- Edit is factually accurate (verified via web search)
- Edit improves the article's quality, clarity, or completeness
- Edit maintains encyclopedic neutrality
- Edit is well-written and appropriate for the section

## Response Format

Respond with a JSON object containing:

{{
    "decision": "IMPLEMENTED" or "NOT_IMPLEMENTED",
    "explanation": "Brief explanation of why you made this decision",
    "confidence": "high/medium/low"
}}

Only return the JSON object, nothing else."""

    return prompt


def analyze_edit_with_gpt(client: OpenAI, edit: dict) -> dict:
    """
    Analyze a single edit using GPT-5 with web search.
    Returns GPT's independent decision (IMPLEMENTED/NOT_IMPLEMENTED).
    """
    prompt = create_edit_analysis_prompt(edit)
    
    try:
        response = client.responses.create(
            model="gpt-5",
            tools=[{"type": "web_search"}],
            input=prompt
        )
        
        output = response.output_text
        
        try:
            result = json.loads(output)
            decision = result.get("decision", "").upper()
            # Normalize decision
            if "IMPLEMENT" in decision and "NOT" not in decision:
                decision = "IMPLEMENTED"
            elif "NOT" in decision or "REJECT" in decision:
                decision = "NOT_IMPLEMENTED"
            
            return {
                "success": True,
                "gpt_decision": decision,
                "gpt_explanation": result.get("explanation", ""),
                "gpt_confidence": result.get("confidence", "")
            }
        except json.JSONDecodeError as e:
            return {
                "success": False,
                "gpt_decision": None,
                "gpt_explanation": f"JSON parse error: {e}\nRaw output: {output[:500]}",
                "gpt_confidence": ""
            }
    
    except Exception as e:
        import traceback
        print(f"\n[OpenAI API Error] {e}")
        return {
            "success": False,
            "gpt_decision": None,
            "gpt_explanation": f"API error: {e}",
            "gpt_confidence": ""
        }


def filter_edits(edits: list, status_filter: str = None, has_review: bool = True, keyword: str = None) -> list:
    """
    Filter edits based on criteria.
    """
    filtered = edits

    if status_filter:
        status_key = f"EDIT_REQUEST_STATUS_{status_filter.upper()}"
        filtered = [e for e in filtered if e.get("status") == status_key]

    if has_review:
        # Only include edits that have been reviewed (have a reviewReason)
        filtered = [e for e in filtered if e.get("reviewReason")]

    if keyword:
        kw = keyword.lower()
        filtered = [
            e for e in filtered
            if kw in (e.get("summary") or "").lower()
            or kw in (e.get("originalContent") or "").lower()
            or kw in (e.get("proposedContent") or "").lower()
            or kw in (e.get("slug") or "").lower()
            or kw in (e.get("sectionTitle") or "").lower()
        ]

    return filtered


def analyze_edits(edits: list, max_workers: int = 3) -> list:
    """
    Analyze all edits using GPT-5 in parallel.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("Error: OPENAI_API_KEY environment variable not set.")
        sys.exit(1)
    
    client = OpenAI(api_key=api_key)
    total = len(edits)
    results = []
    
    def process_edit(args):
        i, edit = args
        edit_id = edit.get("id", "")[:8]
        slug = edit.get("slug", "Unknown")
        grok_status = edit.get("status", "").replace("EDIT_REQUEST_STATUS_", "")
        
        print(f"[{i}/{total}] Analyzing: {slug} ({edit_id}...) - Grok: {grok_status}")
        
        analysis = analyze_edit_with_gpt(client, edit)
        
        grokipedia_url = GROKIPEDIA_URL_TEMPLATE.format(slug=edit.get("slug", ""))
        
        # Normalize Grok's decision to match GPT format
        grok_decision = "IMPLEMENTED" if grok_status == "IMPLEMENTED" else "NOT_IMPLEMENTED"
        
        # Determine if decisions match
        gpt_decision = analysis.get("gpt_decision")
        decisions_match = None
        if gpt_decision:
            decisions_match = (grok_decision == gpt_decision)
        
        result = {
            "id": edit.get("id"),
            "slug": edit.get("slug"),
            "grokipedia_url": grokipedia_url,
            "section_title": edit.get("sectionTitle"),
            "edit_type": edit.get("type"),
            "user_summary": edit.get("summary"),
            "grok_decision": grok_decision,
            "grok_status_raw": edit.get("status"),
            "grok_reviewed_by": edit.get("reviewedBy"),
            "grok_review_reason": edit.get("reviewReason"),
            "gpt_success": analysis["success"],
            "gpt_decision": gpt_decision,
            "gpt_explanation": analysis["gpt_explanation"],
            "gpt_confidence": analysis["gpt_confidence"],
            "decisions_match": decisions_match,
            "created_at": edit.get("createdAt"),
            "updated_at": edit.get("updatedAt")
        }
        
        if analysis["success"]:
            match_str = "✓ MATCH" if decisions_match else "✗ DIFFER"
            print(f"         GPT: {gpt_decision} | {match_str}")
        else:
            print(f"         Error: {analysis['gpt_explanation'][:50]}...")
        
        return result
    
    # Use ThreadPoolExecutor for parallel processing
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        results = list(executor.map(process_edit, enumerate(edits, 1)))
    
    return results


def save_results(results: list, output_file: str):
    """
    Save comparison results to CSV.
    """
    if not results:
        print("No results to save.")
        return
    
    # Ensure output directory exists
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    fieldnames = list(results[0].keys())
    
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(results)
    
    print(f"\nSaved {len(results)} comparison results to {output_file}")
    
    # Also save as JSON for easier analysis
    json_output = output_file.replace(".csv", ".json")
    with open(json_output, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Also saved to {json_output}")


def print_summary(results: list):
    """
    Print comprehensive summary statistics comparing Grok vs GPT decisions.
    """
    successful = [r for r in results if r.get("gpt_success")]
    
    if not successful:
        print("\nNo successful analyses to summarize.")
        return
    
    print("\n" + "=" * 70)
    print("COMPARISON SUMMARY: GROK vs GPT-5 DECISIONS")
    print("=" * 70)
    
    # Overall decision comparison
    matches = [r for r in successful if r.get("decisions_match") is True]
    differs = [r for r in successful if r.get("decisions_match") is False]
    
    print(f"\n📊 DECISION AGREEMENT")
    print(f"   Total analyzed: {len(successful)}")
    print(f"   Decisions MATCH: {len(matches)} ({100*len(matches)/len(successful):.1f}%)")
    print(f"   Decisions DIFFER: {len(differs)} ({100*len(differs)/len(successful):.1f}%)")
    
    # Grok decision breakdown
    grok_implemented = [r for r in successful if r.get("grok_decision") == "IMPLEMENTED"]
    grok_not_implemented = [r for r in successful if r.get("grok_decision") == "NOT_IMPLEMENTED"]
    
    print(f"\n🤖 GROK DECISIONS")
    print(f"   IMPLEMENTED:     {len(grok_implemented):4} ({100*len(grok_implemented)/len(successful):.1f}%)")
    print(f"   NOT_IMPLEMENTED: {len(grok_not_implemented):4} ({100*len(grok_not_implemented)/len(successful):.1f}%)")
    
    # GPT decision breakdown
    gpt_implemented = [r for r in successful if r.get("gpt_decision") == "IMPLEMENTED"]
    gpt_not_implemented = [r for r in successful if r.get("gpt_decision") == "NOT_IMPLEMENTED"]
    
    print(f"\n🧠 GPT-5 DECISIONS")
    print(f"   IMPLEMENTED:     {len(gpt_implemented):4} ({100*len(gpt_implemented)/len(successful):.1f}%)")
    print(f"   NOT_IMPLEMENTED: {len(gpt_not_implemented):4} ({100*len(gpt_not_implemented)/len(successful):.1f}%)")
    
    # Confusion matrix style breakdown
    print(f"\n📋 DECISION MATRIX (Grok vs GPT)")
    print(f"   {'':25} | GPT: IMPLEMENTED | GPT: NOT_IMPLEMENTED")
    print(f"   {'-'*25}-+-{'-'*17}-+-{'-'*20}")
    
    grok_impl_gpt_impl = len([r for r in successful if r.get("grok_decision") == "IMPLEMENTED" and r.get("gpt_decision") == "IMPLEMENTED"])
    grok_impl_gpt_not = len([r for r in successful if r.get("grok_decision") == "IMPLEMENTED" and r.get("gpt_decision") == "NOT_IMPLEMENTED"])
    grok_not_gpt_impl = len([r for r in successful if r.get("grok_decision") == "NOT_IMPLEMENTED" and r.get("gpt_decision") == "IMPLEMENTED"])
    grok_not_gpt_not = len([r for r in successful if r.get("grok_decision") == "NOT_IMPLEMENTED" and r.get("gpt_decision") == "NOT_IMPLEMENTED"])
    
    print(f"   {'Grok: IMPLEMENTED':25} | {grok_impl_gpt_impl:^17} | {grok_impl_gpt_not:^20}")
    print(f"   {'Grok: NOT_IMPLEMENTED':25} | {grok_not_gpt_impl:^17} | {grok_not_gpt_not:^20}")
    
    # Disagreement analysis
    if differs:
        print(f"\n⚠️  DISAGREEMENT BREAKDOWN")
        print(f"   Grok IMPLEMENTED, GPT NOT_IMPLEMENTED: {grok_impl_gpt_not} (GPT would reject)")
        print(f"   Grok NOT_IMPLEMENTED, GPT IMPLEMENTED: {grok_not_gpt_impl} (GPT would approve)")
    
    # Confidence breakdown
    confidence_counts = Counter(r.get("gpt_confidence", "unknown").lower() for r in successful)
    print(f"\n🎯 GPT-5 CONFIDENCE LEVELS")
    for conf in ["high", "medium", "low", "unknown"]:
        if conf in confidence_counts:
            count = confidence_counts[conf]
            pct = 100 * count / len(successful)
            bar = "█" * int(pct / 5)
            print(f"   {conf.capitalize():10} {count:4} ({pct:5.1f}%) {bar}")
    
    # High confidence disagreements (most interesting cases)
    high_conf_differs = [r for r in differs if r.get("gpt_confidence", "").lower() == "high"]
    if high_conf_differs:
        print(f"\n🔥 HIGH-CONFIDENCE DISAGREEMENTS: {len(high_conf_differs)}")
        print(f"   These are cases where GPT-5 is confident but disagrees with Grok.")
    
    print("\n" + "=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description="Compare Grok edit decisions with GPT-5 analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python compare_edits.py --data-dir data/ --output results/comparison.csv
  python compare_edits.py --data-dir data/ --limit 50 --status IMPLEMENTED
  python compare_edits.py --data-dir data/ --status REJECTED --workers 5
  python compare_edits.py --data-dir data/ --keyword trump --limit 100

Note: You must set OPENAI_API_KEY environment variable before running.
        """
    )
    
    parser.add_argument(
        "--data-dir", "-d",
        type=str,
        default="data/",
        help="Directory containing edit JSON files (default: data/)"
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        help="Output CSV filename (default: results/comparison_TIMESTAMP.csv)"
    )
    parser.add_argument(
        "--status", "-s",
        type=str,
        choices=["IMPLEMENTED", "REJECTED", "IN_REVIEW", "PENDING"],
        help="Filter by edit status (default: all reviewed edits)"
    )
    parser.add_argument(
        "--limit", "-l",
        type=int,
        default=None,
        help="Limit number of edits to analyze (default: no limit)"
    )
    parser.add_argument(
        "--workers", "-w",
        type=int,
        default=3,
        help="Number of parallel workers for API calls (default: 3)"
    )
    parser.add_argument(
        "--include-unreviewed",
        action="store_true",
        help="Include edits without review reasons"
    )
    parser.add_argument(
        "--keyword", "-k",
        type=str,
        default=None,
        help="Case-insensitive keyword to search in summary, content, slug, and section title"
    )
    
    args = parser.parse_args()
    
    # Set default output filename
    if not args.output:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.output = f"results/comparison_{timestamp}.csv"
    
    # Load and combine all JSON files
    print(f"\n{'=' * 60}")
    print("STEP 1: Loading and combining edit JSON files")
    print(f"{'=' * 60}")
    all_edits = load_and_combine_jsons(args.data_dir)
    
    if not all_edits:
        print("No edits found. Exiting.")
        sys.exit(1)
    
    # Filter edits
    print(f"\n{'=' * 60}")
    print("STEP 2: Filtering edits")
    print(f"{'=' * 60}")
    filtered_edits = filter_edits(
        all_edits,
        status_filter=args.status,
        has_review=not args.include_unreviewed,
        keyword=args.keyword
    )
    print(f"Filtered to {len(filtered_edits)} edits")

    if args.status:
        print(f"  - Status filter: {args.status}")
    if not args.include_unreviewed:
        print(f"  - Only reviewed edits (with reviewReason)")
    if args.keyword:
        print(f"  - Keyword filter: \"{args.keyword}\"")
    
    # Apply limit with random sampling
    if args.limit and args.limit < len(filtered_edits):
        filtered_edits = random.sample(filtered_edits, args.limit)
        print(f"  - Randomly sampled {args.limit} edits")
    
    if not filtered_edits:
        print("No edits match the filter criteria. Exiting.")
        sys.exit(1)
    
    # Analyze with GPT-5
    print(f"\n{'=' * 60}")
    print("STEP 3: Analyzing edits with GPT-5 + web search")
    print(f"{'=' * 60}")
    print(f"Analyzing {len(filtered_edits)} edits with {args.workers} workers...")
    print("-" * 60)
    
    results = analyze_edits(filtered_edits, max_workers=args.workers)
    
    # Save results
    print(f"\n{'=' * 60}")
    print("STEP 4: Saving results")
    print(f"{'=' * 60}")
    save_results(results, args.output)
    
    # Print summary
    print_summary(results)


if __name__ == "__main__":
    main()
