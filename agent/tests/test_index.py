from pathlib import Path

from app.index_build import build_index
from app.index_java import parse_java
from app.redact import redact


def test_java_parser_finds_class_and_method(tmp_path):
    source = '''
    @Service
    public class PermissionService {
        public PermissionService() {}
        public boolean canAccess(String id) {
            return true;
        }
    }
    '''
    symbols, _ = parse_java("PermissionService.java", source)
    names = {(s["symbol_kind"], s["symbol_name"]) for s in symbols}
    assert ("类", "PermissionService") in names
    assert ("方法", "canAccess") in names
    assert ("方法", "PermissionService") in names


def test_redact_secrets():
    text = "api_key=sk-abcdefghijklmnopqrstuvwxyz password=supersecret"
    out = redact(text)
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in out
    assert "supersecret" not in out


def test_redact_keeps_python_calls_parseable():
    source = 'api_key=env_str("LLM_API_KEY", "OPENAI_API_KEY")\n'
    out = redact(source)
    assert "env_str" in out
    import ast
    ast.parse(out)


def test_redact_keeps_java_field_assignment_parseable():
    from app.index_java import parse_java_file
    source = """
public class AuthController {
    private final String secret;
    public AuthController(String secret) {
        this.secret = secret;
    }
}
"""
    out = redact(source)
    _, _, error = parse_java_file("AuthController.java", out)
    assert error is None
    assert "this.secret = secret;" in out


def test_build_index_python(tmp_path):
    (tmp_path / "app.py").write_text("class Foo:\n    def bar(self):\n        return 1\n", encoding="utf-8")
    index = build_index(tmp_path)
    names = {s["symbol_name"] for s in index["symbols"]}
    assert "Foo" in names
    assert "bar" in names
