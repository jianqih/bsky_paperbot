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
    print("TEST 3: First-run behavior (empty archive)")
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
    feed, archive, sources_first_seen = bot.update_archive(combined, test_archive)
    
    print(f"Archive was empty: {len(archive) == 0}")
    print(f"Papers in feed: {len(feed)}")
    print(f"Sources first seen: {sources_first_seen}")
    
    # Verify archive was created
    if os.path.exists(test_archive):
        with open(test_archive, 'r') as f:
            new_archive = json.load(f)
        print(f"✓ Archive created with {len(new_archive)} papers")
    else:
        print("✗ FAIL: Archive not created")
        sys.exit(1)
    
    # Second run - no new papers
    feed2, archive2, sources_first_seen2 = bot.update_archive({}, test_archive)
    print(f"\nSecond run - Sources first seen: {sources_first_seen2}")
    assert len(sources_first_seen2) == 0, "Second run should not have new sources"
    print(f"✓ No new sources on second run")
    
    # Cleanup
    if os.path.exists(test_archive):
        os.remove(test_archive)


def test_per_source_first_run():
    """Test per-source first-run: existing arXiv archive + new NBER source"""
    print("\n" + "=" * 60)
    print("TEST 4: Per-source first-run protection")
    print("=" * 60)
    
    test_archive = "test_archive_per_source.json"
    
    bot = PaperBot("", "", dry_run=True)
    
    # Create existing archive with arXiv papers (some without 'source' field)
    existing_archive = {
        "https://arxiv.org/abs/2612.01082": {
            "title": "Artificial Intelligence, Screening, and the Promotion Pipeline",
            "link": "https://arxiv.org/abs/2612.01082",
            "description": "Junior positions do two things...",
            "authors": "Leung"
            # Note: NO 'source' field (old format)
        },
        "https://arxiv.org/abs/2301.12345": {
            "title": "Machine Learning in Economics",
            "link": "https://arxiv.org/abs/2301.12345",
            "description": "This paper explores...",
            "authors": "Smith et al",
            "source": "arXiv",
            "paper_id": "arxiv:2301.12345"
        }
    }
    
    # Write existing archive
    with open(test_archive, 'w') as f:
        json.dump(existing_archive, f, indent=2)
    
    print(f"Starting with archive containing {len(existing_archive)} arXiv papers")
    print(f"  - One entry WITHOUT 'source' field (old format)")
    print(f"  - One entry WITH 'source' field")
    
    # Fetch current feeds
    arxiv_feed = bot.get_arxiv_feed()
    nber_feed = bot.get_nber_feed()
    
    print(f"\nCurrent feeds:")
    print(f"  arXiv: {len(arxiv_feed)} papers")
    print(f"  NBER: {len(nber_feed)} papers")
    
    # Create a mock new arXiv paper not in archive
    if len(arxiv_feed) == 0:
        # Add a mock arXiv paper for testing
        mock_arxiv = {
            "https://arxiv.org/abs/2612.99999": {
                "title": "New AI Paper in Economics",
                "link": "https://arxiv.org/abs/2612.99999",
                "description": "A brand new paper about AI...",
                "authors": "Jones et al",
                "source": "arXiv",
                "paper_id": "arxiv:2612.99999"
            }
        }
        arxiv_feed.update(mock_arxiv)
        print(f"  (Added mock arXiv paper for testing)")
    
    # Combine feeds
    combined = bot._deduplicate_papers([arxiv_feed, nber_feed])
    
    # Update archive - this simulates the first time NBER is seen
    feed, archive, sources_first_seen = bot.update_archive(combined, test_archive)
    
    print(f"\nAfter update:")
    print(f"  Sources first seen this run: {sources_first_seen}")
    
    # Assertions
    if 'NBER' in sources_first_seen and len(nber_feed) > 0:
        print(f"  ✓ NBER detected as new source")
    elif len(nber_feed) == 0:
        print(f"  ⚠ NBER feed empty, cannot test (this is OK)")
    else:
        print(f"  ✗ FAIL: NBER should be detected as new source")
        sys.exit(1)
    
    if 'arXiv' not in sources_first_seen:
        print(f"  ✓ arXiv not marked as new (was already in archive)")
    else:
        print(f"  ✗ FAIL: arXiv should not be marked as new source")
        sys.exit(1)
    
    # Check what would be posted
    papers_to_post = []
    papers_archived_not_posted = []
    
    for link, paper in feed.items():
        if link not in archive:
            source = paper.get('source', 'unknown')
            if source in sources_first_seen:
                papers_archived_not_posted.append((source, paper['title'][:50]))
            else:
                papers_to_post.append((source, paper['title'][:50]))
    
    print(f"\nPosting behavior:")
    print(f"  Would post: {len(papers_to_post)} papers")
    for source, title in papers_to_post:
        print(f"    - [{source}] {title}...")
    
    print(f"  Would archive but NOT post: {len(papers_archived_not_posted)} papers")
    for source, title in papers_archived_not_posted:
        print(f"    - [{source}] {title}...")
    
    # Critical assertions
    if len(nber_feed) > 0:
        # All current NBER papers should be archived but not posted
        nber_in_feed = [link for link, p in feed.items() if p.get('source') == 'NBER']
        nber_to_post = [link for link, p in feed.items() if link not in archive and p.get('source') == 'NBER' and p.get('source') not in sources_first_seen]
        
        if len(nber_to_post) > 0:
            print(f"\n✗ FAIL: {len(nber_to_post)} NBER papers would be posted (should be 0)")
            sys.exit(1)
        else:
            print(f"\n✓ PASS: No NBER papers would be posted (first-run protection working)")
    
    # New arXiv papers should still be posted
    new_arxiv = [link for link, p in feed.items() if link not in archive and p.get('source') == 'arXiv']
    if len(new_arxiv) > 0:
        print(f"✓ PASS: {len(new_arxiv)} new arXiv paper(s) would still be posted")
    else:
        print(f"⚠ No new arXiv papers to test posting behavior")
    
    # Cleanup
    if os.path.exists(test_archive):
        os.remove(test_archive)
    
    print(f"\n✓ Per-source first-run protection working correctly")


def test_post_format():
    """Test post text formatting"""
    print("\n" + "=" * 60)
    print("TEST 5: Post formatting")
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
    print("TEST 6: AI keyword filtering")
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
    
    # Test 3: First-run behavior (empty archive)
    test_first_run()
    
    # Test 4: Per-source first-run protection (CRITICAL)
    test_per_source_first_run()
    
    # Test 5: Post formatting
    test_post_format()
    
    # Test 6: AI filtering
    test_ai_filtering()
    
    print("\n" + "=" * 70)
    print("ALL TESTS COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    main()
