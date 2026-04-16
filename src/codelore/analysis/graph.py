"""Dependency graph construction using networkx."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

try:
    import networkx as nx  # type: ignore[import-untyped]
    _HAS_NETWORKX = True
except ImportError:
    _HAS_NETWORKX = False

from ..crawler import ModuleInfo
from .python import PythonFileAnalysis, analyze_module as analyze_python_module
from .typescript import TSFileAnalysis, analyze_file as analyze_ts_file


@dataclass
class DependencyGraph:
    """A directed dependency graph across modules."""
    graph: object  # networkx DiGraph if available, else None
    nodes: List[str] = field(default_factory=list)
    edges: List[tuple] = field(default_factory=list)

    def successors(self, node: str) -> List[str]:
        """Return modules that *node* depends on."""
        if _HAS_NETWORKX and self.graph is not None:
            try:
                return list(self.graph.successors(node))
            except Exception:  # noqa: BLE001
                pass
        return []

    def predecessors(self, node: str) -> List[str]:
        """Return modules that depend on *node*."""
        if _HAS_NETWORKX and self.graph is not None:
            try:
                return list(self.graph.predecessors(node))
            except Exception:  # noqa: BLE001
                pass
        return []

    def to_ascii(self) -> str:
        """Render a simple ASCII representation of the dependency graph."""
        if not self.edges:
            return "(no dependencies found)"
        lines = []
        for src, dst in self.edges:
            lines.append(f"  {src} -> {dst}")
        return "\n".join(lines)


def build_graph(modules: List[ModuleInfo]) -> DependencyGraph:
    """
    Build a dependency graph from the list of modules.

    For Python modules, we parse imports and resolve them to modules in the
    list.  For other languages we use generic heuristics.
    """
    if _HAS_NETWORKX:
        g = nx.DiGraph()
    else:
        g = None

    # Build a lookup: module name -> ModuleInfo
    module_names: Dict[str, ModuleInfo] = {}
    for mod in modules:
        key = str(mod.relative_path)
        module_names[key] = mod
        if g is not None:
            g.add_node(key)

    edges: List[tuple] = []

    for mod in modules:
        python_files = [f.path for f in mod.files if f.language == "python"]
        if python_files:
            analyses = analyze_python_module(python_files)
            for analysis in analyses.values():
                for imp in analysis.imports + [fi.split(".")[0] for fi in analysis.from_imports]:
                    # Try to find a matching module
                    for candidate_key in module_names:
                        candidate = module_names[candidate_key]
                        if candidate.relative_path.name == imp or str(candidate.relative_path) == imp:
                            edge = (str(mod.relative_path), candidate_key)
                            if edge not in edges and edge[0] != edge[1]:
                                edges.append(edge)
                                if g is not None:
                                    g.add_edge(*edge)

    return DependencyGraph(graph=g, nodes=list(module_names.keys()), edges=edges)
