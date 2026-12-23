"""Python 结构索引。用标准库 ast，只解析语法树，不 import、不执行。"""

from __future__ import annotations

import ast
from typing import Any, Dict, List, Optional, Tuple


def parse_python(file_path: str, source: str) -> Tuple[List[Dict[str, Any]], int, Optional[str]]:
    lines = source.splitlines()
    line_count = max(1, len(lines))
    symbols: List[Dict[str, Any]] = [{
        "file_path": file_path,
        "symbol_kind": "文件",
        "symbol_name": file_path.split("/")[-1],
        "start_line": 1,
        "end_line": line_count,
        "annotations": [],
        "language": "python",
        "owner": "",
    }]
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        where = f"第 {exc.lineno} 行" if exc.lineno else "未知位置"
        return symbols, line_count, f"Python 语法解析失败：{exc.msg}（{where}）"

    _visit(tree, file_path, "", symbols)
    return symbols, line_count, None


def _visit(node: ast.AST, file_path: str, owner: str, symbols: List[Dict[str, Any]]) -> None:
    next_owner = owner
    if isinstance(node, ast.ClassDef):
        symbols.append({
            "file_path": file_path,
            "symbol_kind": "类",
            "symbol_name": node.name,
            "start_line": node.lineno,
            "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
            "annotations": [_decorator_name(d) for d in node.decorator_list],
            "language": "python",
            "owner": owner,
        })
        next_owner = node.name
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        symbols.append({
            "file_path": file_path,
            "symbol_kind": "方法",
            "symbol_name": node.name,
            "start_line": node.lineno,
            "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
            "annotations": [_decorator_name(d) for d in node.decorator_list],
            "language": "python",
            "owner": owner,
        })
    for child in ast.iter_child_nodes(node):
        _visit(child, file_path, next_owner, symbols)


def _decorator_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _decorator_name(node.func)
    return "decorator"
