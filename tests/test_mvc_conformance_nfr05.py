import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTROLLERS_DIR = ROOT / "src" / "controllers"
TEMPLATES_DIR = ROOT / "src" / "templates"

RAW_SQL_PATTERN = re.compile(
    r"\b(SELECT\s+\*\s+FROM\s+\w+|SELECT\s+[\w\.,]+\s+FROM\s+\w+\s+(?:WHERE|JOIN|ORDER|GROUP|LIMIT)|INSERT\s+INTO\s+\w+|UPDATE\s+\w+\s+SET\s+\w+\s*=|DELETE\s+FROM\s+\w+|DROP\s+TABLE\s+|ALTER\s+TABLE\s+)\b",
    re.IGNORECASE,
)

FORBIDDEN_VIEW_PATTERNS = [
    re.compile(r"\bdb\.session\b"),
    re.compile(r"\bdb\.engine\b"),
    re.compile(r"\bsqlalchemy\b", re.IGNORECASE),
    re.compile(r"\bsqlite3\b", re.IGNORECASE),
    re.compile(r"\bpymysql\b", re.IGNORECASE),
    re.compile(r"\.query\.(filter|filter_by|all|first|get|get_or_404)\b"),
    RAW_SQL_PATTERN,
]


def test_controllers_have_no_raw_sql_nfr05():
    controller_files = sorted(CONTROLLERS_DIR.glob("*.py"))
    assert len(controller_files) >= 6

    violations = []
    for path in controller_files:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in ("sqlite3", "pymysql"):
                violations.append(f"{path.name}:{node.lineno}: forbidden DB driver import '{node.module}'")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in ("sqlite3", "pymysql"):
                        violations.append(f"{path.name}:{node.lineno}: forbidden DB driver import '{alias.name}'")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("execute", "executemany"):
                    violations.append(f"{path.name}:{node.lineno}: raw execute() call in controller")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if RAW_SQL_PATTERN.search(node.value):
                    violations.append(f"{path.name}:{node.lineno}: raw SQL string literal found")

    assert not violations, "NFR-05 MVC Violations in Controllers:\n" + "\n".join(violations)


def test_views_have_no_database_logic_nfr05():
    template_files = sorted(TEMPLATES_DIR.rglob("*.html"))
    assert len(template_files) >= 10

    violations = []
    for path in template_files:
        content = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(content.splitlines(), start=1):
            for pattern in FORBIDDEN_VIEW_PATTERNS:
                if pattern.search(line):
                    rel = path.relative_to(ROOT)
                    violations.append(f"{rel}:{lineno}: {line.strip()}")

    assert not violations, "NFR-05 MVC Violations in Views:\n" + "\n".join(violations)