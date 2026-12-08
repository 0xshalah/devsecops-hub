import importlib.util
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_load_test():
    path = ROOT_DIR / "scripts" / "load_test.py"
    spec = importlib.util.spec_from_file_location("load_test_mod", str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_load_test_percentiles_and_budget_evaluation():
    mod = _load_load_test()
    assert hasattr(mod, "compute_percentiles")
    assert hasattr(mod, "evaluate_report")

    durations = [float(i) for i in range(1, 101)]
    stats = mod.compute_percentiles(durations)
    assert stats["p50_ms"] == 50.0
    assert stats["p95_ms"] == 95.0
    assert stats["p99_ms"] == 99.0

    ok = mod.evaluate_report({"p95_ms": 120.0}, {200: 50}, budget_p95_ms=500.0)
    assert ok is True
    over_budget = mod.evaluate_report({"p95_ms": 550.0}, {200: 50}, budget_p95_ms=500.0)
    assert over_budget is False
    has_500 = mod.evaluate_report({"p95_ms": 20.0}, {200: 49, 500: 1}, budget_p95_ms=500.0)
    assert has_500 is False


def test_seed_100k_and_bench_script_safety():
    seed_sql = ROOT_DIR / "scripts" / "seed_100k.sql"
    bench_sh = ROOT_DIR / "scripts" / "perf_100k_bench.sh"
    perf_doc = ROOT_DIR / "docs" / "runbooks" / "performance.md"
    assert seed_sql.is_file()
    assert bench_sh.is_file()
    assert perf_doc.is_file()

    sql_text = seed_sql.read_text(encoding="utf-8")
    assert "generate_series(1, 100)" in sql_text
    assert "generate_series(1, 100000)" in sql_text

    sh_text = bench_sh.read_text(encoding="utf-8")
    assert "devsecops_perf_100k" in sh_text
    assert "DROP DATABASE IF EXISTS \"devsecops\"" not in sh_text
