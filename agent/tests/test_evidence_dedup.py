"""对照证据优先给方法，不把类和它的构造方法拆成两条。"""

from app.gap import analyze_gaps


SYMBOLS = [
    {"file_path": "src/PermissionService.java", "symbol_kind": "类", "symbol_name": "PermissionService",
     "start_line": 10, "end_line": 40, "language": "java", "owner": ""},
    {"file_path": "src/PermissionService.java", "symbol_kind": "方法", "symbol_name": "PermissionService",
     "start_line": 12, "end_line": 14, "language": "java", "owner": "PermissionService"},
    {"file_path": "src/PermissionService.java", "symbol_kind": "方法", "symbol_name": "canAccess",
     "start_line": 16, "end_line": 28, "language": "java", "owner": "PermissionService"},
]


def test_gap_evidence_prefers_method_over_class_and_constructor():
    gaps = analyze_gaps(
        [{"text": "了解权限设计", "category": "技能"}],
        "做过权限隔离。",
        [],
        SYMBOLS,
        {},
    )
    evidence = gaps[0]["code_evidence"]
    labels = [(item.get("owner") or "", item["symbol"]) for item in evidence]
    assert ("PermissionService", "canAccess") in labels
    assert not any(item["symbol"] == "PermissionService" and item.get("kind") == "类" for item in evidence)
    assert not any(item["symbol"] == "PermissionService" and item.get("kind") == "方法" for item in evidence)
