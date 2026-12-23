"""Java 结构索引。用 tree-sitter 解析语法树，不编译、不运行仓库代码。

行号取自语法节点，内部类、泛型、重载、注解，以及字符串和注释里的花括号都按语法处理。
解析出错的文件仍尽量抽出已识别符号，同时把失败原因交给调用方记录。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from tree_sitter import Language, Parser
import tree_sitter_java

_LANGUAGE = Language(tree_sitter_java.language())
_PARSER = Parser(_LANGUAGE)

TYPE_KINDS = {
    "class_declaration": "类",
    "interface_declaration": "接口",
    "enum_declaration": "枚举",
    "record_declaration": "记录",
    "annotation_type_declaration": "注解",
}
METHOD_NODES = {"method_declaration", "constructor_declaration", "annotation_type_element_declaration"}


def parse_java(file_path: str, source: str) -> Tuple[List[Dict[str, Any]], int]:
    symbols, line_count, _ = parse_java_file(file_path, source)
    return symbols, line_count


def parse_java_file(file_path: str, source: str) -> Tuple[List[Dict[str, Any]], int, Optional[str]]:
    lines = source.splitlines()
    line_count = max(1, len(lines))
    file_symbol = {
        "file_path": file_path,
        "symbol_kind": "文件",
        "symbol_name": file_path.split("/")[-1],
        "start_line": 1,
        "end_line": line_count,
        "annotations": [],
        "language": "java",
        "owner": "",
    }
    try:
        tree = _PARSER.parse(source.encode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [file_symbol], line_count, f"Java 语法解析失败：{exc}"

    symbols: List[Dict[str, Any]] = []
    _walk(tree.root_node, file_path, "", symbols)
    symbols.append(file_symbol)
    error = None
    if tree.root_node.has_error:
        error = "Java 语法解析发现错误，行号可能不完整"
    return symbols, line_count, error


def _walk(node, file_path: str, owner: str, symbols: List[Dict[str, Any]]) -> None:
    next_owner = owner
    if node.type in TYPE_KINDS:
        name = _node_name(node)
        if name:
            symbols.append(_symbol(file_path, TYPE_KINDS[node.type], name, node, owner))
            next_owner = name
    elif node.type in METHOD_NODES:
        name = _node_name(node)
        if name:
            symbols.append(_symbol(file_path, "方法", name, node, owner))
    for child in node.children:
        _walk(child, file_path, next_owner, symbols)


def _symbol(file_path: str, kind: str, name: str, node, owner: str) -> Dict[str, Any]:
    return {
        "file_path": file_path,
        "symbol_kind": kind,
        "symbol_name": name,
        "start_line": node.start_point[0] + 1,
        "end_line": node.end_point[0] + 1,
        "annotations": _annotations(node),
        "language": "java",
        "owner": owner or "",
    }


def _node_name(node) -> str:
    name = node.child_by_field_name("name")
    if name is not None and name.text:
        return name.text.decode("utf-8")
    for child in node.children:
        if child.type == "identifier" and child.text:
            return child.text.decode("utf-8")
    return ""


def _annotations(node) -> List[str]:
    found: List[str] = []
    for child in node.children:
        if child.type != "modifiers":
            continue
        for item in child.children:
            if item.type not in {"annotation", "marker_annotation"}:
                continue
            ident = item.child_by_field_name("name")
            text = ""
            if ident is not None and ident.text:
                text = ident.text.decode("utf-8")
            elif item.text:
                text = item.text.decode("utf-8").lstrip("@").split("(")[0]
            text = text.split(".")[-1].strip()
            if text and text not in found:
                found.append(text)
    return found
