"""Java 索引用语法树，覆盖内部类、泛型、重载、注解，以及字符串和注释里的花括号。"""

from app.index_build import build_index
from app.index_java import parse_java
from app.index_python import parse_python


SOURCE = '''
@Service
public class Outer<T> {
    public class Inner {
        @Deprecated
        public <R> R pick(R value) {
            String text = "{ not a block }";
            // }
            return value;
        }
    }

    public String name() {
        return "a";
    }

    public String name(int times) {
        return "b";
    }
}
'''

ANNOTATED = '''
public class Api {
    @RequestMapping(value = "/a/{id}", method = RequestMethod.GET)
    @SuppressWarnings({"unchecked", "rawtypes"})
    public Map<String, Object> get(String id) {
        return null;
    }
}
'''


def test_java_syntax_covers_inner_generic_overload_annotation_and_braces():
    symbols, _ = parse_java("Outer.java", SOURCE)
    by_name = {}
    for item in symbols:
        by_name.setdefault(item["symbol_name"], []).append(item)
    assert any(item["symbol_kind"] == "类" for item in by_name["Outer"])
    assert any(item["symbol_kind"] == "类" and item.get("owner") == "Outer" for item in by_name["Inner"])
    picks = by_name["pick"]
    assert len(picks) == 1
    assert picks[0]["start_line"] == 5
    assert picks[0]["end_line"] == 10
    assert "Deprecated" in picks[0]["annotations"]
    names = by_name["name"]
    assert len(names) == 2
    assert names[0]["start_line"] != names[1]["start_line"]
    outer = next(item for item in symbols if item["symbol_name"] == "Outer" and item["symbol_kind"] == "类")
    assert "Service" in outer["annotations"]
    assert outer["end_line"] >= 20

    annotated, _ = parse_java("Api.java", ANNOTATED)
    getters = [item for item in annotated if item["symbol_name"] == "get"]
    assert len(getters) == 1
    assert getters[0]["start_line"] == 3
    assert getters[0]["end_line"] == 7
    assert "RequestMapping" in getters[0]["annotations"]
    assert "SuppressWarnings" in getters[0]["annotations"]


def test_broken_java_file_is_recorded(tmp_path):
    (tmp_path / "Broken.java").write_text("public class Broken {", encoding="utf-8")
    index = build_index(tmp_path)
    assert any(item["file"] == "Broken.java" for item in index["parse_errors"])


def test_broken_python_file_is_recorded(tmp_path):
    (tmp_path / "broken.py").write_text("def oops(:\n", encoding="utf-8")
    symbols, _, error = parse_python("broken.py", "def oops(:\n")
    assert error
    index = build_index(tmp_path)
    assert any(item["file"] == "broken.py" for item in index["parse_errors"])
    assert symbols
