"""Phase 8 tests: the pipeline orchestrator (stops on failure, never reports a failure as success)."""
from src.run_pipeline import (STEPS, StepSkipped, format_summary, main, overall_status, run_steps)


def ok(ctx):
    ctx.setdefault("log", []).append("ok")
    return "fine"


def boom(ctx):
    raise RuntimeError("something broke")


def skip(ctx):
    raise StepSkipped("skipped on purpose")


def never(ctx):
    raise AssertionError("must not run after a failure")


def test_all_steps_succeed():
    results = run_steps([("a", ok), ("b", ok)], {})
    assert [r.status for r in results] == ["OK", "OK"] and overall_status(results) == "SUCCESS"


def test_failure_stops_pipeline_and_later_steps_are_skipped_not_run():
    ctx = {}
    results = run_steps([("a", ok), ("b", boom), ("c", never), ("d", never)], ctx)
    assert [r.status for r in results] == ["OK", "FAILED", "SKIPPED", "SKIPPED"]
    assert "RuntimeError: something broke" in results[1].detail
    assert "earlier step failed" in results[2].detail
    assert overall_status(results) == "FAILED" and ctx["log"] == ["ok"]


def test_step_skipped_on_purpose_is_not_a_failure_and_not_called_success():
    results = run_steps([("a", ok), ("b", skip), ("c", ok)], {})
    assert [r.status for r in results] == ["OK", "SKIPPED", "OK"]
    assert overall_status(results) == "COMPLETED WITH SKIPPED STEPS"


def test_summary_text_is_honest():
    failed = format_summary(run_steps([("3. Load into MongoDB", boom), ("4. EDA", never)], {}))
    assert "RESULT: FAILED" in failed and "SUCCESS" not in failed and "--skip-mongodb" in failed
    good = format_summary(run_steps([("a", ok)], {}))
    assert "RESULT: SUCCESS" in good
    partial = format_summary(run_steps([("a", skip)], {}))
    assert "COMPLETED WITH SKIPPED STEPS" in partial and "not fully executed" in partial


def test_main_exit_codes():
    assert main([], steps=[("a", ok)]) == 0
    assert main([], steps=[("a", skip)]) == 0
    assert main([], steps=[("a", boom)]) == 1


def test_real_pipeline_has_the_required_order():
    names = [n for n, _ in STEPS]
    keys = ["Validate", "Clean", "MongoDB", "Exploratory", "forecasting", "segmentation", "insights", "Excel"]
    positions = [next(i for i, n in enumerate(names) if k.lower() in n.lower()) for k in keys]
    assert positions == sorted(positions) and len(names) == 8
