"""Tests for the static analysis modules."""

from __future__ import annotations

from pathlib import Path

import pytest

# Path to the fixtures directory
FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLE_PYTHON_DIR = FIXTURES_DIR / "sample_python"


class TestPythonAnalysis:
    """Tests for the Python AST analyzer."""

    def test_analyze_utils_file(self):
        """analyze_file should extract functions, classes, and imports."""
        from codelore.analysis.python import analyze_file

        result = analyze_file(SAMPLE_PYTHON_DIR / "utils.py")

        assert result.errors == []
        assert "greet" in result.defined_functions
        assert "add" in result.defined_functions
        assert "Calculator" in result.defined_classes
        assert "os" in result.imports
        assert "sys" in result.imports

    def test_analyze_main_file(self):
        """analyze_file should detect from-imports."""
        from codelore.analysis.python import analyze_file

        result = analyze_file(SAMPLE_PYTHON_DIR / "main.py")

        assert result.errors == []
        assert "main" in result.defined_functions
        # from utils import greet, add
        assert any("greet" in fi for fi in result.from_imports)
        assert any("add" in fi for fi in result.from_imports)

    def test_analyze_module(self):
        """analyze_module should process multiple files."""
        from codelore.analysis.python import analyze_module

        files = [
            SAMPLE_PYTHON_DIR / "main.py",
            SAMPLE_PYTHON_DIR / "utils.py",
        ]
        results = analyze_module(files)
        assert len(results) == 2
        assert all(len(v.errors) == 0 for v in results.values())

    def test_analyze_nonexistent_file(self):
        """analyze_file should record an error for missing files."""
        from codelore.analysis.python import analyze_file

        result = analyze_file(Path("/nonexistent/file.py"))
        assert len(result.errors) > 0

    def test_analyze_syntax_error(self, tmp_path):
        """analyze_file should handle syntax errors gracefully."""
        from codelore.analysis.python import analyze_file

        bad_file = tmp_path / "bad.py"
        bad_file.write_text("def foo(\n  # unclosed\n", encoding="utf-8")

        result = analyze_file(bad_file)
        assert len(result.errors) > 0
        assert "SyntaxError" in result.errors[0]


class TestGenericAnalysis:
    """Tests for the generic fallback analyzer."""

    def test_analyze_python_file_as_generic(self):
        """generic analyzer should extract apparent imports."""
        from codelore.analysis.generic import analyze_file

        result = analyze_file(SAMPLE_PYTHON_DIR / "utils.py", language="python")

        assert result.errors == []
        assert result.line_count > 0

    def test_c_includes(self, tmp_path):
        """Generic analyzer should find C #include directives."""
        from codelore.analysis.generic import analyze_file

        c_file = tmp_path / "main.c"
        c_file.write_text('#include <stdio.h>\n#include "mylib.h"\nint main() {}\n')

        result = analyze_file(c_file, language="c")
        assert "stdio.h" in result.apparent_imports
        assert "mylib.h" in result.apparent_imports


class TestCrawler:
    """Tests for the repository crawler."""

    def test_crawl_sample_directory(self):
        """crawl should find Python files in sample_python."""
        from codelore.config import Config
        from codelore.crawler import crawl

        config = Config()
        modules = crawl(SAMPLE_PYTHON_DIR, config)

        # Sample directory itself should be found
        assert len(modules) >= 1
        all_files = [f for m in modules for f in m.files]
        py_files = [f for f in all_files if f.language == "python"]
        assert len(py_files) >= 2

    def test_crawl_respects_exclude(self, tmp_path):
        """crawl should skip files matching exclude patterns."""
        from codelore.config import Config
        from codelore.crawler import crawl

        # Create a file that should be excluded
        excluded = tmp_path / "migrations"
        excluded.mkdir()
        (excluded / "001_initial.py").write_text("# migration\n")

        # Create a normal file
        (tmp_path / "app.py").write_text("x = 1\n")

        config = Config()
        modules = crawl(tmp_path, config)

        all_files = [f for m in modules for f in m.files]
        all_paths = [str(f.relative_path) for f in all_files]
        assert not any("migrations" in p for p in all_paths)
        assert any("app.py" in p for p in all_paths)

    def test_crawl_skips_large_files(self, tmp_path):
        """crawl should skip files larger than max_file_size_kb."""
        from codelore.config import Config, GenerateConfig
        from codelore.crawler import crawl

        large_file = tmp_path / "large.py"
        large_file.write_bytes(b"x = 1\n" * 20000)  # ~120KB

        config = Config(generate=GenerateConfig(max_file_size_kb=100))
        modules = crawl(tmp_path, config)

        all_files = [f for m in modules for f in m.files]
        all_paths = [str(f.relative_path) for f in all_files]
        assert not any("large.py" in p for p in all_paths)


class TestDependencyGraph:
    """Tests for the dependency graph builder."""

    def test_build_graph_no_deps(self, tmp_path):
        """build_graph should handle a module with no detected dependencies."""
        from codelore.analysis.graph import build_graph
        from codelore.config import Config
        from codelore.crawler import crawl

        (tmp_path / "standalone.py").write_text("x = 1\n")

        config = Config()
        modules = crawl(tmp_path, config)
        graph = build_graph(modules)

        assert isinstance(graph.nodes, list)
        assert isinstance(graph.edges, list)

    def test_graph_ascii(self, tmp_path):
        """to_ascii should return a string."""
        from codelore.analysis.graph import build_graph
        from codelore.config import Config
        from codelore.crawler import crawl

        (tmp_path / "a.py").write_text("import b\n")
        b_dir = tmp_path / "b"
        b_dir.mkdir()
        (b_dir / "__init__.py").write_text("x = 1\n")

        config = Config()
        modules = crawl(tmp_path, config)
        graph = build_graph(modules)

        result = graph.to_ascii()
        assert isinstance(result, str)


class TestWriter:
    """Tests for the context file writer."""

    def test_write_creates_skill_md(self, tmp_path):
        """write_context_files should create SKILL.md files."""
        from codelore.config import Config
        from codelore.crawler import ModuleInfo, FileInfo, crawl
        from codelore.generation.writer import write_context_files

        # Create a simple source file
        src_file = tmp_path / "src" / "mymodule.py"
        src_file.parent.mkdir(parents=True)
        src_file.write_text("def hello(): pass\n")

        config = Config()
        modules = crawl(tmp_path, config)

        contents = {}
        for m in modules:
            contents[str(m.relative_path)] = "# SKILL.md\n\n## What It Does\nDoes stuff.\n"

        lore_dir = tmp_path / ".lore"
        db_path = lore_dir / "index.db"

        written = write_context_files(modules, contents, lore_dir, db_path)

        assert len(written) > 0
        for path in written:
            assert path.exists()
            assert path.name == "SKILL.md"


class TestFreshnessChecker:
    """Tests for the staleness checker."""

    def test_stale_when_no_db(self, tmp_path):
        """check_staleness should report all modules as stale when no DB exists."""
        from codelore.config import Config
        from codelore.crawler import crawl
        from codelore.freshness.checker import check_staleness

        (tmp_path / "app.py").write_text("x = 1\n")

        config = Config()
        modules = crawl(tmp_path, config)
        db_path = tmp_path / ".lore" / "index.db"  # does not exist

        results = check_staleness(modules, db_path)
        assert all(r.is_stale for r in results)

    def test_fresh_after_write(self, tmp_path):
        """Modules should be fresh immediately after context is written."""
        from codelore.config import Config
        from codelore.crawler import crawl
        from codelore.freshness.checker import check_staleness
        from codelore.generation.writer import write_context_files

        (tmp_path / "app.py").write_text("x = 1\n")

        config = Config()
        modules = crawl(tmp_path, config)

        lore_dir = tmp_path / ".lore"
        db_path = lore_dir / "index.db"

        contents = {str(m.relative_path): "# SKILL.md\n" for m in modules}
        write_context_files(modules, contents, lore_dir, db_path)

        results = check_staleness(modules, db_path)
        assert all(not r.is_stale for r in results)

    def test_stale_after_file_change(self, tmp_path):
        """Modules should be stale after a source file is modified."""
        from codelore.config import Config
        from codelore.crawler import crawl
        from codelore.freshness.checker import check_staleness
        from codelore.generation.writer import write_context_files

        src = tmp_path / "app.py"
        src.write_text("x = 1\n")

        config = Config()
        modules = crawl(tmp_path, config)

        lore_dir = tmp_path / ".lore"
        db_path = lore_dir / "index.db"

        contents = {str(m.relative_path): "# SKILL.md\n" for m in modules}
        write_context_files(modules, contents, lore_dir, db_path)

        # Modify the source file
        src.write_text("x = 2  # changed\n")

        # Re-crawl to pick up new content
        modules2 = crawl(tmp_path, config)
        results = check_staleness(modules2, db_path)
        assert any(r.is_stale for r in results)
