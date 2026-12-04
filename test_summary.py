#!/usr/bin/env python3
"""
Test script to demonstrate the post text format with summary.
Does not post to Bluesky or trigger workflows.
"""
import json
import re

def extract_summary(abstract: str, max_length: int) -> str:
    """Extract a short summary from the abstract, truncating cleanly on sentence or word boundary"""
    if len(abstract) <= max_length:
        return abstract
    
    # Try to truncate on sentence boundary first
    sentences = re.split(r'(?<=[.!?])\s+', abstract)
    summary = ""
    for sentence in sentences:
        if len(summary) + len(sentence) + 1 <= max_length:
            summary += sentence + " "
        else:
            break
    
    summary = summary.strip()
    
    # If we got at least one sentence, return it
    if summary and len(summary) >= 50:
        return summary
    
    # Otherwise, truncate on word boundary
    truncated = abstract[:max_length].rsplit(' ', 1)[0]
    return truncated + "..."

def build_post_text(title: str, authors: str, description: str) -> str:
    """Build the post text as create_post would"""
    base_text = f"📈🤖\n{title}\nBy {authors}\n"
    link_label_length = len("arXiv")  # The visible link text
    
    # Calculate remaining space for summary
    max_summary_length = 300 - len(base_text) - link_label_length - 2  # 2 for "\n\n"
    
    summary = extract_summary(description, max_summary_length)
    post_text = f"{base_text}\n{summary}"
    
    return post_text

def main():
    # Load the example paper from archive
    with open("combined_econ_ai.json", "r") as f:
        archive = json.load(f)
    
    # Get the specific paper
    paper_link = "https://arxiv.org/abs/2612.01082"
    if paper_link not in archive:
        print(f"Paper {paper_link} not found in archive")
        return
    
    paper = archive[paper_link]
    
    # Build post text
    post_text = build_post_text(paper["title"], paper["authors"], paper["description"])
    
    # The actual post would include the "arXiv" link, so we simulate that for counting
    # In Bluesky, the link appears as the text "arXiv" which counts toward the limit
    full_post_with_link = f"arXiv{post_text}"
    
    print("=" * 80)
    print("Example Post Text for arXiv 2612.01082")
    print("=" * 80)
    print()
    print("Title:", paper["title"])
    print()
    print("Post text (with 'arXiv' link at the start):")
    print("-" * 80)
    print(full_post_with_link)
    print("-" * 80)
    print()
    print(f"Character count: {len(full_post_with_link)} / 300")
    print()
    print("Note: The actual post would have:")
    print("  - 'arXiv' as a clickable link")
    print("  - An attached image with the full abstract")
    print("  - The full abstract in the image alt text")
    print()

if __name__ == "__main__":
    main()
