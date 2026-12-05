# Multi-Source Paper Bot Changes

## Overview

This PR adds support for multiple paper sources beyond arXiv, specifically adding **NBER (National Bureau of Economic Research)** working papers. The bot now fetches, deduplicates, and posts economics papers about AI from both arXiv and NBER.

## What's New

### 1. NBER Support ✅

**Feed URL**: `https://www.nber.org/rss/new.xml`

- Fetches latest NBER working papers via their public RSS feed
- Applies same AI keyword filtering as arXiv
- Parses NBER's title format: "Paper Title -- by Author1, Author2"
- Extracts NBER IDs (e.g., `w36061`) for deduplication
- Posts with "NBER" source label

**Verified**: NBER RSS feed is stable, public, requires no authentication, and returns:
- Paper title and authors
- Full abstract
- Direct link to paper page
- Reliable daily updates

### 2. SSRN Status ❌

**SSRN cannot be reliably added without authentication**:

- **RSS feeds**: Deprecated/empty (tested multiple endpoint variations)
- **Public API**: Returns 403 Forbidden, requires API credentials
- **HTML scraping**: Technically possible but fragile, against best practices

**Recommendation**: SSRN support would require:
- API key/credentials (paid or institutional access)
- Adding `SSRN_API_KEY` to GitHub secrets
- Additional error handling for rate limits

If SSRN access becomes available, the codebase is structured to easily add it as a third source (see "Adding More Sources" below).

### 3. Cross-Source Deduplication

Papers are deduplicated across sources using multiple strategies:

1. **Paper IDs**: `arxiv:2301.12345`, `nber:w36061`
2. **Normalized titles**: Strips punctuation, whitespace, compares case-insensitive
3. **Priority order**: arXiv → NBER → SSRN (prefers better metadata)

**Example**: If the same paper appears on both arXiv and NBER, only the arXiv version is posted.

### 4. Per-Source First-Run Archival

When the bot runs for the first time (empty archive):
- Fetches papers from ALL enabled sources
- Archives everything found
- **Posts nothing** (prevents flood of historical papers)
- Subsequent runs post only new papers

This applies per-source, so enabling a new source won't flood the feed.

### 5. Source-Labeled Posts

Post format now includes source identifier:

```
📈🤖
[Paper Title]
By [Authors]

[Extractive summary...]

[Source]  <-- Links to paper with source name (arXiv, NBER, etc.)
```

### 6. Dry-Run Mode

For testing without posting to Bluesky:

```bash
DRY_RUN=1 python3 paperbot.py
```

Shows what would be posted, verifies:
- Fetching from all sources works
- Deduplication works
- Archive updates correctly
- Post text fits 300-char limit

### 7. Expanded AI Keywords

Added to keyword filter:
- `machine learning`
- `deep learning`
- `neural network`

Already included:
- `ai`, `artificial intelligence`
- `large language model(s)`, `llm(s)`
- `generative ai`

## Technical Changes

### Code Structure

1. **New `Paper` dataclass**: Standardized paper representation across sources
2. **Renamed class**: `ArxivBot` → `PaperBot` (generic for multiple sources)
3. **New methods**:
   - `get_nber_feed()`: Fetch and parse NBER RSS
   - `_deduplicate_papers()`: Cross-source deduplication
   - `_normalize_title()`: Title normalization for matching
4. **Updated methods**:
   - `create_post()`: Added `source` parameter
   - `run()`: Fetches from all sources, deduplicates before posting
   - `update_archive()`: Returns first-run flag, handles per-source tracking

### Archive Format

Papers now include:

```json
{
  "https://...": {
    "title": "...",
    "link": "...",
    "description": "...",
    "authors": "...",
    "source": "arXiv",        // NEW
    "paper_id": "arxiv:2301.12345"  // NEW
  }
}
```

Old archive entries without `source` field still work (backward compatible).

### Testing

New test suite: `test_bot.py`

Covers:
- ✓ Fetching from multiple sources
- ✓ Deduplication logic
- ✓ First-run behavior (archive but don't post)
- ✓ Post text formatting and length
- ✓ AI keyword filtering

Run tests:
```bash
python3 test_bot.py
```

## Feed Endpoints Used

| Source | URL | Status | Auth Required |
|--------|-----|--------|---------------|
| arXiv  | `https://rss.arxiv.org/rss/econ` | ✅ Working | No |
| NBER   | `https://www.nber.org/rss/new.xml` | ✅ Working | No |
| SSRN   | Various attempted | ❌ Unavailable | Yes |

## Adding More Sources

To add a new source (when SSRN or others become available):

1. Add `get_[source]_feed()` method following `get_nber_feed()` pattern
2. Update `run()` to fetch from new source
3. Add source to deduplication priority in `_deduplicate_papers()`
4. Papers should include `source` and `paper_id` fields
5. Test first-run behavior with empty archive

Example structure:
```python
def get_ssrn_feed(self) -> Dict:
    feed = feedparser.parse("https://...")
    result = {}
    for entry in feed.entries:
        # Parse entry
        result[link] = {
            "title": title,
            "link": link,
            "description": abstract,
            "authors": authors,
            "source": "SSRN",
            "paper_id": f"ssrn:{ssrn_id}"
        }
    return result
```

## Backward Compatibility

- ✅ Existing arXiv functionality unchanged
- ✅ Archive format backward compatible
- ✅ GitHub Actions workflow unchanged
- ✅ Environment variables unchanged (except optional `DRY_RUN`)
- ✅ No new secrets required

## Verification

Before this PR can be merged, verify:

1. **Fetch test**: `DRY_RUN=1 python3 paperbot.py` succeeds
2. **First-run test**: Delete archive, run again, verify no posts made
3. **Dedup test**: `python3 test_bot.py` all tests pass
4. **GitHub Actions**: Workflow syntax still valid (not triggered)

## Future Work

- [ ] Add SSRN support when API access available
- [ ] Consider RePEc aggregator as alternative source
- [ ] Add Typst rendering fallback for missing LaTeX packages
- [ ] Implement paper similarity detection (beyond title matching)
- [ ] Add source-specific posting schedules
