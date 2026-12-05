# Multi-Source Paper Bot Changes

## Overview

This PR adds support for multiple paper sources beyond arXiv, specifically adding **NBER (National Bureau of Economic Research)** working papers. The bot now fetches, deduplicates, and posts economics papers about AI from both arXiv and NBER.

## What's New

### 1. NBER Support ✅

**Feed URL**: `https://www.nber.org/rss/new.xml`

- Fetches latest NBER working papers via public RSS feed (no authentication)
- Applies same AI keyword filtering as arXiv
- Parses NBER's title format: "Paper Title -- by Author1, Author2"
- Extracts NBER IDs (e.g., `w36061`) for deduplication
- Posts with "NBER" source label

### 2. SSRN Status ❌

**SSRN cannot be reliably added without authentication**:

- RSS feeds: Deprecated/empty
- Public API: Returns 403 Forbidden, requires credentials
- Would require: API key, new GitHub secret, rate-limit handling

Code is structured to easily add SSRN when credentials become available.

### 3. Cross-Source Deduplication

Papers are deduplicated using:

1. **Paper IDs**: `arxiv:2301.12345`, `nber:w36061`
2. **Normalized titles**: Strips punctuation/whitespace, case-insensitive
3. **Priority order**: arXiv → NBER (prefers better metadata)

If the same paper appears on both sources, only the arXiv version is posted.

### 4. Per-Source First-Run Protection

**Problem**: Adding NBER to an existing arXiv archive would post all current NBER papers at once (flood).

**Solution**: Track which sources have been seen before:
- If a source has never appeared in the archive, archive its current papers but **do not post them**
- Papers from sources already in the archive are posted normally
- Works even with old archive entries lacking a `source` field (infers from link/paper_id)

**Example**: Production archive has arXiv papers. After this PR merges:
- First run: Archives current NBER papers, posts 0 from NBER
- Subsequent runs: Posts only new NBER papers (and continues posting new arXiv papers)

**Implementation**:
- `update_archive()` returns `sources_first_seen` (set of source names)
- `run()` skips posting papers from sources in `sources_first_seen`
- Source inference: `arxiv.org` / `arxiv:` → arXiv, `nber.org` / `nber:` → NBER

### 5. Source-Labeled Posts

Post format includes source identifier:

```
📈🤖
[Paper Title]
By [Authors]

[Summary...]

NBER  <-- Links to paper with source name
```

### 6. Expanded AI Keywords

Added: `machine learning`, `deep learning`, `neural network`

Already included: `ai`, `artificial intelligence`, `llm(s)`, `generative ai`

### 7. Dry-Run Mode

```bash
DRY_RUN=1 python3 paperbot.py
```

Tests without posting to Bluesky.

## Technical Changes

### Code
- Renamed `ArxivBot` → `PaperBot`
- Added `get_nber_feed()`, `_deduplicate_papers()`, `_infer_source_from_link()`
- Updated `create_post()` (added `source` parameter)
- Updated `run()` (fetches all sources, skips posting from new sources)
- Updated `update_archive()` (returns `sources_first_seen` set)

### Archive Format

Papers now include `source` and `paper_id` fields (old entries without these still work):

```json
{
  "https://...": {
    "title": "...",
    "source": "NBER",
    "paper_id": "nber:w36061"
  }
}
```

### Testing

`test_bot.py` covers:
- Multi-source fetching
- Deduplication
- Per-source first-run protection (critical test with existing arXiv archive)
- Post formatting
- AI keyword filtering

## Backward Compatibility

✅ Existing arXiv functionality unchanged  
✅ Archive format backward compatible (old entries work)  
✅ GitHub Actions workflow unchanged  
✅ No new secrets required
