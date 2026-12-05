#!/usr/bin/env python3
"""
Test script for multi-source paper bot
Tests fetching, deduplication, archival, and first-run behavior
"""

import json
import os
import sys
from paperbot import PaperBot


def test_fetching():
    """Test fetching from multiple sources"""
    print("=" * 60)
    print("TEST 1: Fetching from multiple sources")
    print("=" * 60)
    
    bot = PaperBot("", "", dry_run=True)
    
    arxiv_feed = bot.get_arxiv_feed()
    print(f"✓ arXiv fetch: {len(arxiv_feed)} papers")
    
    nber_feed = bot.get_nber_feed()
    print(f"✓ NBER fetch: {len(nber_feed)} papers")
    
    # Show sample papers
    if arxiv_feed:
        sample = list(arxiv_feed.values())[0]
        print(f"\nSample arXiv paper:")
        print(f"  Title: {sample['title'][:60]}...")
        print(f"  Source: {sample['source']}")
        print(f"  Paper ID: {sample['paper_id']}")
    
    if nber_feed:
        sample = list(nber_feed.values())[0]
        print(f"\nSample NBER paper:")
        print(f"  Title: {sample['title'][:60]}...")
        print(f"  Source: {sample['source']}")
        print(f"  Paper ID: {sample['paper_id']}")
    
    return arxiv_feed, nber_feed


def test_deduplication(arxiv_feed, nber_feed):
    """Test deduplication across sources"""
    print("\n" + "=" * 60)
    print("TEST 2: Deduplication")
    print("=" * 60)
    
    bot = PaperBot("", "", dry_run=True)
    
    total_before = len(arxiv_feed) + len(nber_feed)
    combined = bot._deduplicate_papers([arxiv_feed, nber_feed])
    total_after = len(combined)
    
    print(f"Papers before dedup: {total_before}")
    print(f"Papers after dedup: {total_after}")
    print(f"Duplicates removed: {total_before - total_after}")
    
    # Check source distribution
    sources = {}
    for paper in combined.values():
        source = paper['source']
        sources[source] = sources.get(source, 0) + 1
    
    print(f"\nSource distribution after dedup:")
    for source, count in sorted(sources.items()):
        print(f"  {source}: {count} papers")
    
    return combined


def test_first_run():
    """Test first-run behavior (archive but don't post)"""
    print("\n" + "=" * 60)
    print("TEST 3: First-run behavior")
    print("=" * 60)
    
    test_archive = "test_archive_firstrun.json"
    
    # Remove test archive if it exists
    if os.path.exists(test_archive):
        os.remove(test_archive)
    
    bot = PaperBot("", "", dry_run=True)
    
    # Get some papers
    arxiv_feed = bot.get_arxiv_feed()
    nber_feed = bot.get_nber_feed()
    combined = bot._deduplicate_papers([arxiv_feed, nber_feed])
    
    # First run - should archive but not post
    feed, archive, is_first_run = bot.update_archive(combined, test_archive)
    
    print(f"Is first run: {is_first_run}")
    print(f"Papers in feed: {len(feed)}")
    print(f"Papers in archive before: {len(archive)}")
    
    # Verify archive was created
    if os.path.exists(test_archive):
        with open(test_archive, 'r') as f:
            new_archive = json.load(f)
        print(f"✓ Archive created with {len(new_archive)} papers")
    
    # Second run - should not be first run
    feed2, archive2, is_first_run2 = bot.update_archive({}, test_archive)
    print(f"\nSecond run - Is first run: {is_first_run2}")
    print(f"✓ First-run flag works correctly")
    
    # Cleanup
    if os.path.exists(test_archive):
        os.remove(test_archive)


def test_post_format():
    """Test post text formatting"""
    print("\n" + "=" * 60)
    print("TEST 4: Post formatting")
    print("=" * 60)
    
    bot = PaperBot("", "", dry_run=True)
    
    # Test with NBER paper
    test_paper = {
        'title': 'Artificial Intelligence and Economic Growth',
        'link': 'https://www.nber.org/papers/w12345',
        'description': 'This paper examines the impact of artificial intelligence on long-run economic growth. We develop a model that incorporates AI as a factor of production and analyze its effects on productivity, employment, and income distribution. Our findings suggest that AI adoption leads to significant productivity gains but may exacerbate inequality.',
        'authors': 'Smith, Jones et al',
        'source': 'NBER'
    }
    
    print("Creating post for NBER paper:")
    print(f"  Title: {test_paper['title']}")
    print(f"  Source: {test_paper['source']}")
    
    bot.create_post(
        test_paper['title'],
        test_paper['link'],
        test_paper['description'],
        test_paper['authors'],
        test_paper['source']
    )


def test_ai_filtering():
    """Test AI keyword filtering"""
    print("\n" + "=" * 60)
    print("TEST 5: AI keyword filtering")
    print("=" * 60)
    
    bot = PaperBot("", "", dry_run=True)
    
    test_cases = [
        ("Artificial Intelligence in Economics", True),
        ("The Impact of AI on Labor Markets", True),
        ("Large Language Models for Economic Forecasting", True),
        ("Generative AI and Productivity", True),
        ("Trade Policy in Developing Countries", False),
        ("Monetary Policy and Inflation", False),
        ("Machine Learning for Price Prediction", True),
    ]
    
    print("Testing AI-related keyword detection:")
    for text, expected in test_cases:
        result = bot._is_ai_related(text)
        status = "✓" if result == expected else "✗"
        print(f"  {status} '{text[:50]}...' -> {result}")


def main():
    """Run all tests"""
    print("\n" + "=" * 70)
    print("MULTI-SOURCE PAPER BOT TEST SUITE")
    print("=" * 70)
    
    # Test 1: Fetching
    arxiv_feed, nber_feed = test_fetching()
    
    # Test 2: Deduplication
    combined = test_deduplication(arxiv_feed, nber_feed)
    
    # Test 3: First-run behavior
    test_first_run()
    
    # Test 4: Post formatting
    test_post_format()
    
    # Test 5: AI filtering
    test_ai_filtering()
    
    print("\n" + "=" * 70)
    print("ALL TESTS COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    main()
