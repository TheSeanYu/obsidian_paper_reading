import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def load_module(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


resolver = load_module("source_resolver", "scripts/resolve_source.py")
extractor = load_module("image_extractor", "scripts/extract_images.py")
paper_analyze = load_module("paper_analyze_legacy", "scripts/paper_analyze_legacy.py")
normalizer = load_module("math_normalizer", "scripts/normalize_obsidian_math.py")


class SourceSupportTests(unittest.TestCase):
    def test_arxiv_and_alphaxiv_detection_is_strict(self):
        self.assertEqual(resolver.normalize_arxiv_id("2606.12345"), "2606.12345")
        self.assertEqual(
            resolver.normalize_arxiv_id("https://arxiv.org/abs/2606.12345v2"),
            "2606.12345v2",
        )
        self.assertEqual(
            resolver.normalize_arxiv_id("https://www.alphaxiv.org/abs/2511.14759"),
            "2511.14759",
        )
        self.assertIsNone(
            resolver.normalize_arxiv_id("https://example.com/posts/2026.0601/")
        )

    def test_markdown_link_normalization(self):
        markdown = "[paper.pdf](https://example.com/paper.pdf)"
        self.assertEqual(resolver.extract_source_reference(markdown), "https://example.com/paper.pdf")
        self.assertEqual(extractor.extract_source_reference(markdown), "https://example.com/paper.pdf")

    def test_html_project_page_detection_without_network(self):
        html = """<!doctype html><html><head>
        <meta property="og:title" content="Local Research Project">
        <meta name="author" content="Research Team">
        </head><body><main>
        <a href="/paper.pdf">Paper</a>
        <a href="https://github.com/acme/robot-policy/tree/main">Code</a>
        </main></body></html>"""
        page = resolver.parse_html_page(html, "https://project.example/research/demo/")
        self.assertEqual(page["source_type"], "project_page")
        self.assertEqual(page["selected_pdf_url"], "https://project.example/paper.pdf")
        self.assertIn("https://project.example/paper.pdf", page["linked_pdfs"])

    def test_html_blog_detection_without_network(self):
        html = """<!doctype html><html><head>
        <meta property="og:type" content="article">
        <meta property="og:title" content="Scaling Laws, Carefully">
        <meta name="author" content="Example Author">
        <meta property="article:published_time" content="2026-06-24">
        </head><body><article><p>Blog evidence.</p></article></body></html>"""
        page = resolver.parse_html_page(html, "https://example.com/posts/scaling/")
        self.assertEqual(page["source_type"], "blog")
        self.assertEqual(page["title"], "Scaling Laws, Carefully")
        self.assertEqual(page["authors"], "Example Author")
        self.assertEqual(page["published_date"], "2026-06-24")

    def test_local_pdf_resolution_does_not_invent_arxiv(self):
        with tempfile.TemporaryDirectory() as work:
            pdf = Path(work) / "paper.pdf"
            pdf.write_bytes(PDF_BYTES)
            result = resolver.resolve_source(str(pdf), work)
            self.assertEqual(result["source_type"], "local_pdf")
            self.assertEqual(result["arxiv_id"], "")
            self.assertEqual(result["selected_pdf_url"], "")

    def test_external_link_detection(self):
        text = """
        Project page: https://robot-policy.github.io/demo/
        Code: https://github.com/Physical-Intelligence/real-time-chunking-kinetix/tree/main
        Blog: https://pi.website/blog/pi05
        """
        urls = paper_analyze.extract_urls_from_text(text)
        self.assertIn("https://github.com/Physical-Intelligence/real-time-chunking-kinetix/tree/main", urls)
        repo = paper_analyze.normalize_github_repo_url(urls[1])
        self.assertEqual(repo, "https://github.com/Physical-Intelligence/real-time-chunking-kinetix")
        detected = paper_analyze.detect_external_links({"source_type": "blog", "canonical_url": "https://pi.website/blog/pi05"})
        self.assertEqual(detected["blog_url"], "https://pi.website/blog/pi05")

    def test_obsidian_math_normalizer(self):
        text = "inline \\(x+y\\)\n\n\\[\na=b\n\\]\n"
        normalized, changed = normalizer.normalize_obsidian_math(text)
        self.assertGreater(changed, 0)
        self.assertIn("inline $x+y$", normalized)
        self.assertIn("$$\na=b\n$$", normalized)
        self.assertNotIn("\\(", normalized)
        self.assertNotIn("\\[", normalized)


if __name__ == "__main__":
    unittest.main()
