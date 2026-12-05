import json
import random
import re
import time
from typing import Dict, Optional, List, Tuple
import feedparser
from atproto import Client, client_utils
import shutil
import subprocess
import hashlib
import tempfile
import os
import xml.etree.ElementTree as ET
import urllib.request
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Paper:
    """Represents a paper from any source"""
    title: str
    link: str
    description: str
    authors: str
    source: str  # 'arXiv', 'NBER', 'SSRN'
    paper_id: str  # Unique identifier for deduplication
    

class PaperBot:
    def __init__(self, handle: str, password: str, dry_run: bool = False):
        self.dry_run = dry_run
        if not dry_run:
            self.client = Client()
            self.client.login(handle, password)
        else:
            self.client = None

    def _render_with_typst(self, title: str, abstract: str, authors: str) -> bytes:
        """Render abstract image using Typst. Returns PNG bytes or raises exception."""
        # Read template
        template_path = os.path.join(os.path.dirname(__file__), "abstract_template.typ")
        with open(template_path, "r") as f:
            template = f.read()

        # Escape special Typst characters in user data
        def escape_typst(text: str) -> str:
            # Escape backslashes first, then special chars
            return (
                text.replace("\\", "\\\\")
                .replace("*", "\\*")
                .replace("<", "\\<")
                .replace(">", "\\>")
                .replace("$", "\\$")
                .replace("#", "\\#")
                .replace("[", "\\[")
                .replace("]", "\\]")
                .replace("{", "\\{")
                .replace("}", "\\}")
                .replace("`", "\\`")
            )

        latex_pattern = re.compile(
            r"(\$\$.*?\$\$|(?<!\\)\$(?:[^$\\]|\\.)+?(?<!\\)\$|\\\[.*?\\\]|\\\(.*?\\\)|\\begin\{.*?\}.*?\\end\{.*?\})",
            re.DOTALL,
        )

        def format_typst(text: str) -> str:
            # Wrap LaTeX-like segments in backticks to avoid Typst parsing.
            parts = []
            last_end = 0
            for match in latex_pattern.finditer(text):
                if match.start() > last_end:
                    parts.append(escape_typst(text[last_end : match.start()]))
                latex = match.group(0).replace("`", "``")
                parts.append(f"`{latex}`")
                last_end = match.end()
            if last_end < len(text):
                parts.append(escape_typst(text[last_end:]))
            return "".join(parts)

        # Populate template
        content = template.replace("{{TITLE}}", format_typst(title))
        content = content.replace("{{AUTHORS}}", format_typst(authors))
        content = content.replace("{{ABSTRACT}}", format_typst(abstract))

        # Create temp files with unique names
        content_hash = hashlib.md5(content.encode()).hexdigest()[:8]
        temp_dir = tempfile.gettempdir()
        typ_path = os.path.join(temp_dir, f"abstract_{content_hash}.typ")
        png_path = os.path.join(temp_dir, f"abstract_{content_hash}.png")

        try:
            # Write populated template
            with open(typ_path, "w") as f:
                f.write(content)

            # Compile with Typst
            result = subprocess.run(
                ["typst", "compile", typ_path, png_path, "--format", "png"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                raise Exception(f"Typst compilation failed: {result.stderr}")

            # Read PNG bytes
            with open(png_path, "rb") as f:
                return f.read()

        finally:
            # Cleanup temp files
            for path in [typ_path, png_path]:
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except:
                        pass  # Ignore cleanup errors

    def create_abstract_image(self, title: str, abstract: str, authors: str) -> bytes:
        """Generate a formatted PNG image of the paper abstract using Typst"""
        return self._render_with_typst(title, abstract, authors)

    def _extract_summary(self, abstract: str, max_length: int) -> str:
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

    def create_post(self, title: str, link: str, description: str, authors: str, source: str = "arXiv"):
        """Create a Bluesky post with paper details and abstract image"""
        # Build post text with summary
        # Bluesky limit is 300 chars including the source link label
        base_text = f"📈🤖\n{title}\nBy {authors}\n"
        link_label = source  # Use source name as link label
        link_label_length = len(link_label)
        
        # Calculate remaining space for summary
        # Reserve some buffer for newlines and formatting
        max_summary_length = 300 - len(base_text) - link_label_length - 2  # 2 for "\n\n"
        
        summary = self._extract_summary(description, max_summary_length)
        post_text = f"{base_text}\n{summary}"

        if self.dry_run:
            print(f"[DRY RUN] Would post: {title[:50]}... from {source}")
            print(f"[DRY RUN] Link: {link}")
            print(f"[DRY RUN] Post length: {len(post_text) + link_label_length}")
            return

        # Generate abstract image
        image_data = self.create_abstract_image(title, description, authors)

        # Upload image with abstract as alt text
        upload = self.client.upload_blob(image_data)

        # Create embed with image
        embed = {
            "$type": "app.bsky.embed.images",
            "images": [
                {
                    "alt": description,  # Full abstract as alt text for accessibility
                    "image": upload.blob,
                }
            ],
        }

        # Create and send post with image
        post_builder = client_utils.TextBuilder().link(link_label, link).text(post_text)
        self.client.send_post(post_builder, embed=embed)

    def _is_ai_related(self, text: str) -> bool:
        """Check if text contains AI-related keywords"""
        text_lower = text.lower()
        
        ai_patterns = [
            r'\bai\b',
            r'artificial\s+intelligence',
            r'large\s+language\s+models?',
            r'\bllms?\b',
            r'generative\s+ai',
            r'machine\s+learning',
            r'deep\s+learning',
            r'neural\s+network'
        ]
        
        for pattern in ai_patterns:
            if re.search(pattern, text_lower):
                return True
        
        return False

    def get_arxiv_feed(self, subject: str = "econ") -> Dict:
        """Fetch and parse arxiv econ RSS feed, filtering for 'new' AI-related papers only"""
        feed = feedparser.parse(f"https://rss.arxiv.org/rss/{subject}")
        result = {}
        
        for entry in feed.entries:
            announce_type = getattr(entry, 'arxiv_announce_type', None)
            
            if announce_type != 'new':
                continue
            
            title = entry.title.strip()
            description = (
                entry.description.split("Abstract:", 1)[1].strip()
                if "Abstract:" in entry.description
                else entry.description.strip()
            )
            
            combined_text = f"{title} {description}"
            if not self._is_ai_related(combined_text):
                continue
            
            link = entry.link.strip()
            # Extract arXiv ID from link
            arxiv_id_match = re.search(r'arxiv\.org/abs/(\d+\.\d+)', link)
            arxiv_id = arxiv_id_match.group(1) if arxiv_id_match else link
            
            result[link] = {
                "title": title,
                "link": link,
                "description": description,
                "authors": ", ".join(
                    [name.split()[-1] for name in entry.author.split(", ")][:3]
                )
                + (" et al" if len(entry.author.split(", ")) > 3 else ""),
                "source": "arXiv",
                "paper_id": f"arxiv:{arxiv_id}"
            }
        
        return result

    def get_nber_feed(self) -> Dict:
        """Fetch and parse NBER RSS feed, filtering for AI-related papers only"""
        feed = feedparser.parse("https://www.nber.org/rss/new.xml")
        result = {}
        
        for entry in feed.entries:
            # Parse title and authors from NBER format: "Title -- by Author1, Author2"
            full_title = entry.title.strip()
            if ' -- by ' in full_title:
                title, authors_str = full_title.rsplit(' -- by ', 1)
            else:
                title = full_title
                authors_str = "Unknown"
            
            description = entry.summary.strip()
            
            # Filter for AI-related content
            combined_text = f"{title} {description}"
            if not self._is_ai_related(combined_text):
                continue
            
            # Format authors (take last names of first 3)
            author_list = [name.strip() for name in authors_str.split(',')]
            authors = ", ".join([name.split()[-1] for name in author_list[:3]])
            if len(author_list) > 3:
                authors += " et al"
            
            # Extract NBER ID from link
            link = entry.link.strip()
            nber_id_match = re.search(r'/papers/(w\d+)', link)
            nber_id = nber_id_match.group(1) if nber_id_match else link
            
            result[link] = {
                "title": title,
                "link": link,
                "description": description,
                "authors": authors,
                "source": "NBER",
                "paper_id": f"nber:{nber_id}"
            }
        
        return result

    def fetch_arxiv_paper(self, arxiv_id: str) -> Optional[Dict]:
        """Fetch a specific paper from arXiv API by ID"""
        try:
            url = f"http://export.arxiv.org/api/query?id_list={arxiv_id}"
            with urllib.request.urlopen(url) as response:
                xml_data = response.read().decode('utf-8')
            
            root = ET.fromstring(xml_data)
            ns = {'atom': 'http://www.w3.org/2005/Atom'}
            
            entry = root.find('atom:entry', ns)
            if entry is None:
                return None
            
            title_elem = entry.find('atom:title', ns)
            summary_elem = entry.find('atom:summary', ns)
            
            authors = []
            for author in entry.findall('atom:author', ns):
                name_elem = author.find('atom:name', ns)
                if name_elem is not None:
                    authors.append(name_elem.text)
            
            if title_elem is None or summary_elem is None:
                return None
            
            title = ' '.join(title_elem.text.split())
            abstract = ' '.join(summary_elem.text.split())
            
            authors_formatted = ", ".join([name.split()[-1] for name in authors[:3]])
            if len(authors) > 3:
                authors_formatted += " et al"
            
            link = f"https://arxiv.org/abs/{arxiv_id}"
            
            return {
                "title": title,
                "link": link,
                "description": abstract,
                "authors": authors_formatted,
                "source": "arXiv",
                "paper_id": f"arxiv:{arxiv_id}"
            }
        except Exception as e:
            print(f"Error fetching arXiv paper {arxiv_id}: {e}")
            return None

    def _normalize_title(self, title: str) -> str:
        """Normalize title for deduplication matching"""
        # Remove extra whitespace, punctuation, and convert to lowercase
        normalized = re.sub(r'[^\w\s]', '', title.lower())
        normalized = ' '.join(normalized.split())
        return normalized
    
    def _deduplicate_papers(self, feeds: List[Dict]) -> Dict:
        """Deduplicate papers across multiple sources using multiple strategies"""
        seen_titles = {}
        seen_ids = {}
        result = {}
        
        # Priority order: arXiv, NBER, SSRN (prefer sources with better metadata)
        all_papers = []
        for feed in feeds:
            all_papers.extend(feed.items())
        
        for link, paper in all_papers:
            paper_id = paper.get('paper_id', link)
            title_normalized = self._normalize_title(paper['title'])
            
            # Check if we've seen this paper by ID
            if paper_id in seen_ids:
                continue
            
            # Check if we've seen this paper by normalized title
            # (catches same paper posted to multiple sources)
            if title_normalized in seen_titles:
                # Keep the first source we saw (priority order)
                continue
            
            # This is a new paper
            seen_ids[paper_id] = True
            seen_titles[title_normalized] = True
            result[link] = paper
        
        return result
    
    def _infer_source_from_link(self, link: str, paper_id: str = None) -> str:
        """Infer source from link or paper_id when source field is missing"""
        if paper_id:
            if paper_id.startswith('arxiv:'):
                return 'arXiv'
            elif paper_id.startswith('nber:'):
                return 'NBER'
            elif paper_id.startswith('ssrn:'):
                return 'SSRN'
        
        if 'arxiv.org' in link:
            return 'arXiv'
        elif 'nber.org' in link:
            return 'NBER'
        elif 'ssrn.com' in link:
            return 'SSRN'
        
        return 'unknown'
    
    def update_archive(self, feed: Dict, archive_file: str = "combined_econ_ai.json") -> Tuple[Dict, Dict, set]:
        """Update archive with new entries
        
        Returns:
            tuple: (feed, archive, sources_first_seen_this_run)
        """
        try:
            with open(archive_file, "r") as f:
                archive = json.load(f)
        except FileNotFoundError:
            archive = {}

        # Track which sources have been seen in archive (infer from links if needed)
        sources_in_archive = set()
        for link, paper in archive.items():
            if isinstance(paper, dict):
                source = paper.get('source')
                if not source:
                    # Infer from link or paper_id for old entries
                    source = self._infer_source_from_link(link, paper.get('paper_id'))
                sources_in_archive.add(source)
        
        # Track sources in current feed
        sources_in_feed = set()
        for paper in feed.values():
            if isinstance(paper, dict):
                sources_in_feed.add(paper.get('source', 'unknown'))
        
        # Find sources appearing for the first time
        sources_first_seen = sources_in_feed - sources_in_archive
        
        # Update archive with new entries
        new_archive = archive.copy()
        for k, v in feed.items():
            if k not in archive:
                new_archive[k] = v

        if len(new_archive) > len(archive):
            with open(archive_file, "w") as f:
                json.dump(new_archive, f, indent=2)

        return feed, archive, sources_first_seen

    def test_post(self, arxiv_id: str, archive_file: str = "combined_econ_ai.json"):
        """Post a specific paper by arXiv ID and add to archive"""
        print(f"Test mode: Fetching and posting arXiv paper {arxiv_id}")
        
        paper = self.fetch_arxiv_paper(arxiv_id)
        if paper is None:
            print(f"Failed to fetch paper {arxiv_id}")
            return
        
        try:
            with open(archive_file, "r") as f:
                archive = json.load(f)
        except FileNotFoundError:
            archive = {}
        
        if paper["link"] in archive:
            print(f"Paper {arxiv_id} already in archive, skipping post.")
        else:
            print(f"Posting: {paper['title']}")
            source = paper.get('source', 'arXiv')
            self.create_post(paper["title"], paper["link"], paper["description"], paper["authors"], source)
            print("Post successful!")
        
        # Add source info if not present
        if 'source' not in paper:
            paper['source'] = 'arXiv'
        if 'paper_id' not in paper:
            paper['paper_id'] = f"arxiv:{arxiv_id}"
        
        archive[paper["link"]] = paper
        with open(archive_file, "w") as f:
            json.dump(archive, f, indent=2)
        print(f"Added {arxiv_id} to archive.")

    def run(self):
        """Main bot loop - fetch from all sources, deduplicate, and post"""
        print("Fetching papers from all sources...")
        
        # Fetch from all sources
        arxiv_feed = self.get_arxiv_feed()
        print(f"  arXiv: found {len(arxiv_feed)} AI-related econ papers")
        
        nber_feed = self.get_nber_feed()
        print(f"  NBER: found {len(nber_feed)} AI-related papers")
        
        # Deduplicate across sources
        combined_feed = self._deduplicate_papers([arxiv_feed, nber_feed])
        print(f"  After deduplication: {len(combined_feed)} unique papers")
        
        # Update archive and get sources seen for first time
        feed, archive, sources_first_seen = self.update_archive(combined_feed)
        
        # If this is completely first run (empty archive), don't post anything
        if len(archive) == 0:
            print(f"First run: archived {len(feed)} AI-related papers. No posts made.")
            return
        
        # Report on new sources
        if sources_first_seen:
            sources_list = ", ".join(sorted(sources_first_seen))
            first_seen_count = sum(1 for v in feed.values() if k not in archive and v.get('source') in sources_first_seen for k in [None])
            # Count papers from new sources
            new_source_papers = []
            for k, v in feed.items():
                if k not in archive and v.get('source') in sources_first_seen:
                    new_source_papers.append(k)
            if new_source_papers:
                print(f"New source(s) detected: {sources_list}")
                print(f"  Archived {len(new_source_papers)} papers from new source(s), not posting (first-run protection)")
        
        # Post new papers, but skip papers from sources we're seeing for the first time
        new_posts = 0
        for k, v in feed.items():
            if k not in archive:
                source = v.get('source', 'arXiv')
                
                # Skip papers from sources being seen for the first time
                if source in sources_first_seen:
                    continue
                
                print(f"Posting from {source}: {v['title'][:60]}...")
                self.create_post(v["title"], v["link"], v["description"], v["authors"], source)
                if not self.dry_run:
                    time.sleep(random.randint(60, 300))
                new_posts += 1
        
        print(f"Posted {new_posts} new papers.")


def main():
    import os

    # Check for dry-run mode
    dry_run = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
    
    # In dry-run mode, we don't need Bluesky credentials
    if dry_run:
        print("=" * 60)
        print("DRY RUN MODE - No posts will be made to Bluesky")
        print("=" * 60)
        bot = PaperBot("", "", dry_run=True)
    else:
        bot = PaperBot(os.environ["BSKYBOT"], os.environ["BSKYPWD"])
    
    test_arxiv_id = os.environ.get("TEST_ARXIV_ID", "").strip()
    
    if test_arxiv_id:
        bot.test_post(test_arxiv_id)
    else:
        bot.run()


if __name__ == "__main__":
    main()
