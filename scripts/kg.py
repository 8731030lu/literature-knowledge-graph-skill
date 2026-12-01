#!/usr/bin/env python3
"""Literature knowledge-graph helper: validate, coverage, normalize, query, export.

Pure standard library for core operations. PNG rendering is optional and uses
matplotlib only when importable; otherwise GraphML + text statistics are still
produced so the run never hard-fails on the preview.

The `validate` command can also mechanically verify that every node/edge quote
appears verbatim in the source material (whitespace-normalized). Pass the
material files (or a directory) with `--sources` to enforce genuine derivation.

Usage:
  python3 kg.py validate graph.json [--sources material1.json material2.json ...]
  python3 kg.py coverage graph.json
  python3 kg.py stats graph.json
  python3 kg.py query graph.json neighbors <node_id>
  python3 kg.py query graph.json relations <type>
  python3 kg.py query graph.json evidence <node_id>
  python3 kg.py query graph.json lookup <substring>
  python3 kg.py normalize graph.json --out graph.norm.json
  python3 kg.py export graph.json --out /app/output
"""
from __future__ import annotations

import json
import re
import sys
import html
from pathlib import Path
from typing import Any, Dict, List

NODE_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion", "condition"}
EDGE_TYPES = {"uses", "compares", "outperforms", "supports", "contradicts",
              "measures", "applies_to", "part_of", "same_as"}
VOICE = {"self", "other"}
STRENGTH_NODE = {"direct", "inferred", "weak"}
STRENGTH_EDGE = {"direct", "inferred"}
STATUS = {"success", "partial", "failed", "indeterminate"}
# Completeness baseline: used by `coverage` (soft guidance), echoed by `validate` only for queries.
MIN_NODES_PER_PAPER = 15
MIN_EDGES_PER_PAPER = 8
MIN_QUERIES = 5
REQUIRED_NODE_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion"}
STRONG_CLAIM_EDGE_TYPES = {"outperforms", "supports", "contradicts"}


def _load(path: str) -> Dict[str, Any]:
    # utf-8-sig tolerates a UTF-8 BOM written by some editors/exporters.
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _collect_strings(obj: Any, out: List[str]) -> None:
    """Recursively collect every string value (paragraph text, labels, quotes…)."""
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_strings(v, out)


def _source_text(path: str) -> str:
    p = Path(path)
    if p.is_dir():
        parts: List[str] = []
        for f in sorted(p.glob("*")):
            if f.is_file():
                parts.append(_source_text(str(f)))
        return "\n".join(parts)
    if p.suffix.lower() == ".json":
        raw = _load(str(p))
        if isinstance(raw, (dict, list)):
            out: List[str] = []
            _collect_strings(raw, out)
            return "\n".join(out)
        return str(raw)
    return p.read_text(encoding="utf-8-sig", errors="replace")


def _node_index(g: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {n["id"]: n for n in g.get("nodes", [])}


def _warn(msg: str) -> None:
    print(f"  WARN {msg}")


def validate(g: Dict[str, Any], sources: List[str] | None = None) -> List[str]:
    """Return list of errors. Empty list means structurally valid."""
    errors: List[str] = []
    if not isinstance(g, dict):
        return ["graph must be a JSON object"]
    if "case_id" not in g or not g.get("case_id"):
        errors.append("missing case_id")
    if g.get("status") not in STATUS:
        errors.append(f"invalid status {g.get('status')!r}")
    papers = g.get("papers") or []
    if not papers:
        errors.append("missing papers")
    source_ids = {p.get("source_id") for p in papers if p.get("source_id")}
    if not source_ids:
        errors.append("papers must declare source_id")

    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    nindex = _node_index(g)
    seen_n = set()
    for i, n in enumerate(nodes):
        nid = n.get("id")
        if not nid:
            errors.append(f"node[{i}] missing id")
            continue
        if nid in seen_n:
            errors.append(f"duplicate node id {nid}")
        seen_n.add(nid)
        for req in ("label", "type", "source_id", "paragraph_id", "quote", "author_voice", "evidence_strength"):
            if not n.get(req):
                errors.append(f"node {nid} missing {req}")
        if n.get("type") not in NODE_TYPES:
            errors.append(f"node {nid} invalid type {n.get('type')!r}")
        if n.get("author_voice") not in VOICE:
            errors.append(f"node {nid} invalid author_voice {n.get('author_voice')!r}")
        if n.get("evidence_strength") not in STRENGTH_NODE:
            errors.append(f"node {nid} invalid evidence_strength {n.get('evidence_strength')!r}")
        if n.get("source_id") and n["source_id"] not in source_ids:
            errors.append(f"node {nid} source_id {n['source_id']!r} not in papers")

    seen_e = set()
    for i, e in enumerate(edges):
        eid = e.get("id")
        if not eid:
            errors.append(f"edge[{i}] missing id")
            continue
        if eid in seen_e:
            errors.append(f"duplicate edge id {eid}")
        seen_e.add(eid)
        for req in ("source", "target", "type", "source_id", "paragraph_id", "quote", "evidence_strength"):
            if not e.get(req):
                errors.append(f"edge {eid} missing {req}")
        if e.get("type") not in EDGE_TYPES:
            errors.append(f"edge {eid} invalid type {e.get('type')!r}")
        if e.get("evidence_strength") not in STRENGTH_EDGE:
            errors.append(f"edge {eid} invalid evidence_strength {e.get('evidence_strength')!r}")
        if e.get("source") and e["source"] not in nindex:
            errors.append(f"edge {eid} source {e['source']!r} not found")
        if e.get("target") and e["target"] not in nindex:
            errors.append(f"edge {eid} target {e['target']!r} not found")
        if e.get("source_id") and e["source_id"] not in source_ids:
            errors.append(f"edge {eid} source_id {e['source_id']!r} not in papers")
        if e.get("type") in STRONG_CLAIM_EDGE_TYPES and not e.get("conditions"):
            if e.get("type") == "outperforms":
                errors.append(f"edge {eid} type=outperforms has no conditions")
            else:
                _warn(f"edge {eid} type={e.get('type')} has no conditions (strong claim should state its conditions)")

    # Rigor: same_as edges must be backed by a merge alignment record.
    alignments = g.get("alignments") or []
    merge_ids = {frozenset(a.get("ids") or []) for a in alignments if a.get("kind") == "merge"}
    for e in edges:
        if e.get("type") == "same_as":
            pair = frozenset({e.get("source"), e.get("target")})
            if pair not in merge_ids and not any(pair <= m for m in merge_ids):
                errors.append(f"edge {e.get('id')} type=same_as has no matching alignments.merge record")

    # Rigor: weak-evidence items must be explicitly recorded in uncertainty.
    uncertainty = g.get("uncertainty") or []
    weak_nodes = [n.get("id") for n in nodes if n.get("evidence_strength") == "weak"]
    if weak_nodes and not uncertainty:
        _warn(f"{len(weak_nodes)} weak-evidence node(s) exist but 'uncertainty' is empty; record the reason for each weak item")

    # Rigor: merged_from should not still appear as an active node.
    active_ids = set(nindex)
    for n in nodes:
        for mid in n.get("merged_from", []) or []:
            if mid in active_ids:
                _warn(f"node {n.get('id')} merged_from {mid!r} is still an active node")

    # Alignment: every alignment record must carry an explicit, non-empty basis.
    for a in alignments:
        if a.get("kind") not in ("merge", "must_not_merge"):
            _warn(f"alignment entry with unknown kind {a.get('kind')!r}")
            continue
        if not (a.get("basis") or "").strip():
            errors.append(f"alignment kind={a.get('kind')} ids={a.get('ids')} missing non-empty basis")
        if not (a.get("ids") or []):
            errors.append(f"alignment kind={a.get('kind')} has empty ids")
        elif len(a.get("ids")) < 2:
            _warn(f"alignment kind={a.get('kind')} ids={a.get('ids')} has fewer than 2 ids")

    # Alignment: same normalized label+type within the SAME paper not merged -> possible duplicate.
    keymap = {}
    for n in nodes:
        key = (n.get("source_id"), _norm(n.get("label")), n.get("type"))
        keymap.setdefault(key, []).append(n.get("id"))
    for key, ids in keymap.items():
        if len(ids) > 1:
            _warn(f"possible duplicate nodes in {key[0]}: {ids} share label+type; merge with basis or record must_not_merge")

    # Duplicate-provenance heuristic: same label+type+source_id+paragraph_id+quote.
    prov = {}
    for n in nodes:
        key = (n.get("label"), n.get("type"), n.get("source_id"), n.get("paragraph_id"), n.get("quote"))
        if key in prov:
            _warn(f"nodes {prov[key]} and {n.get('id')} share identical provenance (possible duplicate)")
        prov[key] = n.get("id")

    queries = g.get("queries") or []
    if len(queries) < MIN_QUERIES:
        errors.append(f"at least {MIN_QUERIES} queries required, got {len(queries)}")
    edge_ids = {e.get("id") for e in edges}
    for q in queries:
        if not q.get("query"):
            errors.append("a query is missing its natural-language text")
        for req in ("result_nodes", "result_edges", "evidence", "undetermined"):
            if req not in q:
                errors.append(f"query {q.get('id', '?')} missing {req}")
        for nid in q.get("result_nodes", []) or []:
            if nid not in nindex:
                errors.append(f"query {q.get('id', '?')} result_node {nid!r} not found in graph")
        for eid in q.get("result_edges", []) or []:
            if eid not in edge_ids:
                errors.append(f"query {q.get('id', '?')} result_edge {eid!r} not found in graph")

    # Mechanical verbatim-quote verification: the strongest guarantee of genuine derivation.
    if sources:
        corpus = _norm("\n".join(_source_text(s) for s in sources))
        for n in nodes:
            q = _norm(n.get("quote"))
            if q and q not in corpus:
                errors.append(f"node {n.get('id')} quote NOT found verbatim in sources")
        for e in edges:
            q = _norm(e.get("quote"))
            if q and q not in corpus:
                errors.append(f"edge {e.get('id')} quote NOT found verbatim in sources")

    return errors


def stats(g: Dict[str, Any]) -> Dict[str, Any]:
    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    types: Dict[str, int] = {}
    for n in nodes:
        types[n.get("type", "?")] = types.get(n.get("type", "?"), 0) + 1
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "query_count": len(g.get("queries") or []),
        "alignment_count": len(g.get("alignments") or []),
        "node_types": types,
    }


def coverage(g: Dict[str, Any]) -> Dict[str, Any]:
    """Per-source completeness report against the baseline."""
    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    per: Dict[str, Dict[str, Any]] = {}
    for n in nodes:
        sid = n.get("source_id", "?")
        row = per.setdefault(sid, {"nodes": 0, "edges": 0, "types": set(), "paragraphs": set()})
        row["nodes"] += 1
        row["types"].add(n.get("type"))
        row["paragraphs"].add(n.get("paragraph_id"))
    for e in edges:
        sid = e.get("source_id", "?")
        row = per.setdefault(sid, {"nodes": 0, "edges": 0, "types": set(), "paragraphs": set()})
        row["edges"] += 1
        row["paragraphs"].add(e.get("paragraph_id"))
    out = {}
    for sid, row in per.items():
        missing_types = sorted(REQUIRED_NODE_TYPES - set(row["types"]))
        out[sid] = {
            "nodes": row["nodes"],
            "edges": row["edges"],
            "node_types_covered": sorted(row["types"]),
            "paragraphs_cited": len(row["paragraphs"]),
            "missing_required_node_types": missing_types,
            "nodes_below_baseline": row["nodes"] < MIN_NODES_PER_PAPER,
            "edges_below_baseline": row["edges"] < MIN_EDGES_PER_PAPER,
        }
    return {
        "baseline": {"min_nodes_per_paper": MIN_NODES_PER_PAPER, "min_edges_per_paper": MIN_EDGES_PER_PAPER,
                     "required_node_types": sorted(REQUIRED_NODE_TYPES)},
        "per_source": out,
    }


def query(g: Dict[str, Any], mode: str, arg: str) -> Dict[str, Any]:
    nindex = _node_index(g)
    edges = g.get("edges") or []
    if mode == "neighbors":
        edges_hit = [e for e in edges if e.get("source") == arg or e.get("target") == arg]
        neighbors = sorted({e.get("source") for e in edges_hit if e.get("source") != arg} |
                           {e.get("target") for e in edges_hit if e.get("target") != arg})
        return {"mode": mode, "node": arg, "result_edges": [e["id"] for e in edges_hit], "result_nodes": neighbors,
                "evidence": [{"source_id": e.get("source_id"), "paragraph_id": e.get("paragraph_id"), "quote": e.get("quote")} for e in edges_hit]}
    if mode == "relations":
        edges_hit = [e for e in edges if e.get("type") == arg]
        return {"mode": mode, "type": arg, "count": len(edges_hit),
                "result_edges": [e["id"] for e in edges_hit],
                "evidence": [{"source_id": e.get("source_id"), "paragraph_id": e.get("paragraph_id"), "quote": e.get("quote")} for e in edges_hit]}
    if mode == "evidence":
        edges_hit = [e for e in edges if e.get("source") == arg or e.get("target") == arg]
        node = nindex.get(arg, {})
        return {"mode": mode, "node": arg,
                "node_evidence": {"source_id": node.get("source_id"), "paragraph_id": node.get("paragraph_id"), "quote": node.get("quote")},
                "edge_evidence": [{"edge": e.get("id"), "source_id": e.get("source_id"), "paragraph_id": e.get("paragraph_id"), "quote": e.get("quote")} for e in edges_hit]}
    if mode == "lookup":
        pat = arg.lower()
        hits = [n["id"] for n in (g.get("nodes") or []) if pat in (n.get("label", "") or "").lower()]
        return {"mode": mode, "substring": arg, "result_nodes": hits}
    raise SystemExit(f"unknown query mode: {mode}")


def normalize(g: Dict[str, Any]) -> Dict[str, Any]:
    """Mechanical name normalization: case-fold + whitespace collapse.
    This does NOT merge nodes; it only writes a stable, deterministic 'label' and fills aliases."""
    norm = re.compile(r"\s+")

    def clean(s: str) -> str:
        return norm.sub(" ", s).strip()

    out = dict(g)
    for n in out.get("nodes", []):
        label = clean(n.get("label", ""))
        if label != n.get("label"):
            aliases = list(n.get("aliases") or [])
            if n.get("label") and n["label"] not in aliases:
                aliases.append(n["label"])
            n["aliases"] = aliases
            n["label"] = label
    return out


def _export_graphml(g: Dict[str, Any], out_path: Path) -> None:
    import xml.etree.ElementTree as ET
    root = ET.Element("graphml", xmlns="http://graphml.graphdrawing.org/xmlns")
    graph = ET.SubElement(root, "graph", id="G", edgedefault="directed")
    ET.SubElement(graph, "key", id="label", **{"for": "node", "attr.name": "label", "attr.type": "string"})
    ET.SubElement(graph, "key", id="type", **{"for": "node", "attr.name": "type", "attr.type": "string"})
    ET.SubElement(graph, "key", id="source_id", **{"for": "node", "attr.name": "source_id", "attr.type": "string"})
    ET.SubElement(graph, "key", id="paragraph_id", **{"for": "node", "attr.name": "paragraph_id", "attr.type": "string"})
    ET.SubElement(graph, "key", id="quote", **{"for": "node", "attr.name": "quote", "attr.type": "string"})
    ET.SubElement(graph, "key", id="etype", **{"for": "edge", "attr.name": "type", "attr.type": "string"})
    ET.SubElement(graph, "key", id="evidence", **{"for": "edge", "attr.name": "evidence", "attr.type": "string"})
    for n in g.get("nodes", []):
        nd = ET.SubElement(graph, "node", id=html.escape(n["id"]))
        for k, keyid in (("label", "label"), ("type", "type"), ("source_id", "source_id"), ("paragraph_id", "paragraph_id"), ("quote", "quote")):
            ET.SubElement(nd, "data", key=keyid).text = html.escape(str(n.get(k, "")))
    for e in g.get("edges", []):
        ed = ET.SubElement(graph, "edge", id=html.escape(e["id"]), source=html.escape(e["source"]), target=html.escape(e["target"]))
        ET.SubElement(ed, "data", key="etype").text = html.escape(e.get("type", ""))
        ev = f"{e.get('source_id','')}::{e.get('paragraph_id','')}:: {e.get('quote','')}"
        ET.SubElement(ed, "data", key="evidence").text = html.escape(ev)
    tree = ET.ElementTree(root)
    tree.write(str(out_path), encoding="utf-8", xml_declaration=True)
    print(f"wrote {out_path}")


def _render_png(g: Dict[str, Any], out_path: Path) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    nindex = _node_index(g)
    from collections import defaultdict
    by_type: Dict[str, List[str]] = defaultdict(list)
    for n in nodes:
        by_type[n.get("type", "?")].append(n["id"])
    pos: Dict[str, tuple] = {}
    x = 0.0
    for t in sorted(by_type):
        for j, nid in enumerate(by_type[t]):
            pos[nid] = (x, -j)
        x += 1.0
    fig, ax = plt.subplots(figsize=(max(6, len(by_type) * 2.4), max(4, len(nodes) * 0.22 + 1)))
    for nid, (px, py) in pos.items():
        ax.scatter(px, py, s=90, zorder=3)
        ax.annotate(nindex[nid].get("label", nid), (px, py), fontsize=8, xytext=(4, 4), textcoords="offset points")
    for e in edges:
        if e["source"] in pos and e["target"] in pos:
            sx, sy = pos[e["source"]]
            tx, ty = pos[e["target"]]
            ax.annotate("", xy=(tx, ty), xytext=(sx, sy),
                        arrowprops=dict(arrowstyle="->", lw=0.8, color="0.6", shrinkA=6, shrinkB=6))
            ax.text((sx + tx) / 2, (sy + ty) / 2, e.get("type", ""), fontsize=6, color="0.35")
    ax.set_xticks(range(len(by_type)))
    ax.set_xticklabels(sorted(by_type), fontsize=8)
    ax.set_axis_off()
    ax.set_title(f"Knowledge graph — {g.get('case_id', '')}")
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=150)
    plt.close(fig)
    print(f"wrote {out_path}")
    return True


def export_graph(g: Dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _export_graphml(g, out_dir / "graph.graphml")
    if _render_png(g, out_dir / "graph.png"):
        pass
    else:
        print("PNG preview skipped (matplotlib unavailable); GraphML + JSON remain authoritative.")


def main(argv: List[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd = argv[1]
    if cmd == "validate":
        g = _load(argv[2])
        sources: List[str] = []
        i = 3
        if i < len(argv) and argv[i] == "--sources":
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                sources.append(argv[i])
                i += 1
        errs = validate(g, sources or None)
        if errs:
            print("INVALID:")
            for e in errs:
                print(f"  - {e}")
            return 1
        print(f"OK: {json.dumps(stats(g), ensure_ascii=False)}")
        print(json.dumps(coverage(g), ensure_ascii=False))
        return 0
    if cmd == "coverage":
        g = _load(argv[2])
        print(json.dumps(coverage(g), ensure_ascii=False, indent=2))
        return 0
    if cmd == "stats":
        g = _load(argv[2])
        print(json.dumps(stats(g), ensure_ascii=False, indent=2))
        return 0
    if cmd == "query":
        g = _load(argv[2])
        print(json.dumps(query(g, argv[3], argv[4]), ensure_ascii=False, indent=2))
        return 0
    if cmd == "normalize":
        g = _load(argv[2])
        out = argv[4] if len(argv) >= 5 and argv[3] == "--out" else (argv[2] + ".norm.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(normalize(g), f, ensure_ascii=False, indent=2)
        print(f"wrote {out}")
        return 0
    if cmd == "export":
        g = _load(argv[2])
        out = Path(argv[4]) if len(argv) >= 5 and argv[3] == "--out" else Path(".")
        export_graph(g, out)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
