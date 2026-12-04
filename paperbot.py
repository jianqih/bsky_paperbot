import json
import random
import re
import time
from typing import Dict, Optional
import feedparser
from atproto import Client, client_utils
import shutil
import subprocess
import hashlib
import tempfile
import os
import xml.etree.ElementTree as ET
import urllib.request


class ArxivBot:
    def __init__(self, handle: str, password: str):
        self.client = Client()
        self.client.login(handle, password)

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

    def create_post(self, title: str, link: str, description: str, authors: str):
        """Create a Bluesky post with paper details and abstract image"""
        # Build post text with summary
        # Bluesky limit is 300 chars including the "arXiv" link label
        base_text = f"📈🤖\n{title}\nBy {authors}\n"
        link_label_length = len("arXiv")  # The visible link text
        
        # Calculate remaining space for summary
        # Reserve some buffer for newlines and formatting
        max_summary_length = 300 - len(base_text) - link_label_length - 2  # 2 for "\n\n"
        
        summary = self._extract_summary(description, max_summary_length)
        post_text = f"{base_text}\n{summary}"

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
        post_builder = client_utils.TextBuilder().link("arXiv", link).text(post_text)
        self.client.send_post(post_builder, embed=embed)

    def _is_ai_related(self, text: str) -> bool:
        """Check if text contains AI-related keywords"""
        text_lower = text.lower()
        
        ai_patterns = [
            r'\bai\b',
            r'artificial\s+intelligence',
            r'large\s+language\s+models?',
            r'\bllms?\b',
            r'generative\s+ai'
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
            
            result[entry.link.strip()] = {
                "title": title,
                "link": entry.link.strip(),
                "description": description,
                "authors": ", ".join(
                    [name.split()[-1] for name in entry.author.split(", ")][:3]
                )
                + (" et al" if len(entry.author.split(", ")) > 3 else ""),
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
                "authors": authors_formatted
            }
        except Exception as e:
            print(f"Error fetching arXiv paper {arxiv_id}: {e}")
            return None

    def update_archive(self, feed: Dict, archive_file: str = "combined_econ_ai.json") -> tuple:
        """Update archive with new entries"""
        try:
            with open(archive_file, "r") as f:
                archive = json.load(f)
        except FileNotFoundError:
            archive = {}

        new_archive = archive.copy()
        for k, v in feed.items():
            if k not in archive:
                new_archive[k] = v

        if len(new_archive) > len(archive):
            with open(archive_file, "w") as f:
                json.dump(new_archive, f)

        return feed, archive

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
            self.create_post(paper["title"], paper["link"], paper["description"], paper["authors"])
            print("Post successful!")
        
        archive[paper["link"]] = paper
        with open(archive_file, "w") as f:
            json.dump(archive, f)
        print(f"Added {arxiv_id} to archive.")

    def run(self):
        """Main bot loop"""
        feed, archive = self.update_archive(self.get_arxiv_feed())
        new_posts = 0
        
        is_first_run = len(archive) == 0
        
        if is_first_run:
            print(f"First run: archived {len(feed)} AI-related papers from econ feed. No posts made.")
            return

        for k, v in feed.items():
            if k not in archive:
                self.create_post(v["title"], v["link"], v["description"], v["authors"])
                time.sleep(random.randint(60, 300))
                new_posts += 1
        
        print(f"Posted {new_posts} new papers.")


def main():
    import os

    bot = ArxivBot(os.environ["BSKYBOT"], os.environ["BSKYPWD"])
    
    test_arxiv_id = os.environ.get("TEST_ARXIV_ID", "").strip()
    
    if test_arxiv_id:
        bot.test_post(test_arxiv_id)
    else:
        bot.run()


if __name__ == "__main__":
    main()
