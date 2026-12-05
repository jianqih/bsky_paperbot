# bsky_paperbot

Bluesky bot that posts economics papers about AI from multiple sources:
- **arXiv** economics RSS feeds (filtered by AI keywords)
- **NBER** working papers (filtered by AI keywords)
- Future: SSRN (requires API credentials)

## Features

- **Multi-source aggregation**: Fetches from arXiv and NBER RSS feeds
- **AI keyword filtering**: Only posts papers related to AI (artificial intelligence, machine learning, LLMs, etc.)
- **Cross-source deduplication**: Prevents posting the same paper twice if it appears on multiple sources
- **First-run protection**: Archives historical papers on first run without posting (prevents flood)
- **Source labeling**: Posts identify whether paper is from arXiv, NBER, etc.

## Make Your Own Bot

+ Fork this repository
+ Create a Bluesky account 
+ Get a Bluesky password / username, and set them in `Settings > Secrets and Variables > BSKYBOT, BSKYPWD`
+ Customize sources or keywords as needed

## Testing

Test the bot without posting to Bluesky:

```bash
DRY_RUN=1 python3 paperbot.py
```

Run the full test suite:

```bash
python3 test_bot.py
```

### Abstract Image Rendering

The bot uses [Typst](https://typst.app/) for professional typesetting of abstract images when available, with automatic fallback to PIL for local development.

- **GitHub Actions**: Typst is automatically installed via `typst-community/setup-typst` action
- **Local development**: Works without Typst (PIL fallback), but installing Typst gives better quality
  - macOS: `brew install typst`
  - Linux: Download from https://github.com/typst/typst/releases

[![GH Arxiv Posterbot](https://github.com/apoorvalal/bsky_paperbot/actions/workflows/post.yml/badge.svg?branch=master)](https://github.com/apoorvalal/bsky_paperbot/actions/workflows/post.yml)
