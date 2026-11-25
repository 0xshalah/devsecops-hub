import ast
from pathlib import Path
import re

import pytest

BACKEND_APP_DIR = Path(__file__).resolve().parents[1] / "app"
DATABASE_PY = BACKEND_APP_DIR / "core" / "database.py"

_FORBIDDEN_SUPABASE_COLS = (
    "raw_user_meta_data",
    "raw_app_meta_data",
    "is_super_admin",
    "encrypted_password",
)


@pytest.mark.security
def test_no_supabase_only_columns_in_backend_app() -> None:
    """Prevent regressions referencing Supabase-only auth.users columns absent in InsForge."""
    offenders: list[str] = []
    for py_file in sorted(BACKEND_APP_DIR.rglob("*.py")):
        content = py_file.read_text(encoding="utf-8")
        for col in _FORBIDDEN_SUPABASE_COLS:
            if col in content:
                offenders.append(f"{py_file.relative_to(BACKEND_APP_DIR)}: {col}")
    assert offenders == [], f"Forbidden Supabase-only columns found: {offenders}"


@pytest.mark.security
def test_no_invalid_audit_logs_raw_sql_columns() -> None:
    """Ensure raw SQL inserts into public.audit_logs use real schema columns (resource_id, metadata)."""
    bad_insert_re = re.compile(
        r"INSERT\s+INTO\s+public\.audit_logs\s*\([^)]*\b(target_id|metadata_json)\b",
        re.IGNORECASE | re.DOTALL,
    )
    offenders: list[str] = []
    for py_file in sorted(BACKEND_APP_DIR.rglob("*.py")):
        content = py_file.read_text(encoding="utf-8")
        if bad_insert_re.search(content):
            offenders.append(str(py_file.relative_to(BACKEND_APP_DIR)))
    assert offenders == [], f"Invalid public.audit_logs raw SQL column names in: {offenders}"


@pytest.mark.security
def test_database_py_try_except_blocks_use_savepoint_or_rollback() -> None:
    """Every try/except around DB execution in database.py must use begin_nested() or rollback()."""
    source = DATABASE_PY.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(DATABASE_PY))

    violations: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        body_src = "\n".join(ast.unparse(stmt) for stmt in node.body)
        has_db_call = any(tok in body_src for tok in (".execute(", ".flush(", ".commit("))
        if not has_db_call:
            continue
        uses_savepoint = "begin_nested(" in body_src
        handlers_src = "\n".join(ast.unparse(h) for h in node.handlers)
        uses_rollback = ".rollback(" in handlers_src
        if not (uses_savepoint or uses_rollback):
            violations.append(f"database.py:{node.lineno}")

    assert violations == [], (
        f"try/except DB blocks in database.py missing savepoint or rollback: {violations}"
    )


@pytest.mark.security
def test_get_db_rolls_back_on_exception() -> None:
    """Verify get_db() dependency rolls back aborted sessions on unhandled exceptions."""
    source = DATABASE_PY.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(DATABASE_PY))
    get_db_fn = next(
        (n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "get_db"),
        None,
    )
    assert get_db_fn is not None
    fn_src = ast.unparse(get_db_fn)
    assert "yield session" in fn_src
    assert "rollback()" in fn_src


@pytest.mark.security
def test_no_naive_datetime_utcnow_in_backend_app() -> None:
    """Prevent asyncpg DataError by banning naive datetime.utcnow() calls."""
    offenders: list[str] = []
    for py_file in sorted(BACKEND_APP_DIR.rglob("*.py")):
        content = py_file.read_text(encoding="utf-8")
        if "datetime.utcnow(" in content:
            offenders.append(str(py_file.relative_to(BACKEND_APP_DIR)))
    assert offenders == [], f"Naive datetime.utcnow() found in: {offenders}"


@pytest.mark.security
def test_global_exception_handler_and_asyncpg_pooler_guard() -> None:
    """Verify global 500 sanitizer in main.py and asyncpg statement_cache_size guard in database.py."""
    main_src = (BACKEND_APP_DIR / "main.py").read_text(encoding="utf-8")
    assert "@app.exception_handler(Exception)" in main_src
    assert "Internal server error" in main_src
    assert "request_id" in main_src

    db_src = DATABASE_PY.read_text(encoding="utf-8")
    assert "statement_cache_size" in db_src
    assert "prepared_statement_name_func" in db_src
