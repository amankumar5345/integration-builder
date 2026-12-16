"""Benchmark the generator across several APIs and write a results table.

    python -m benchmark.run_benchmark            # uses benchmark/targets.yaml
Outputs benchmark/results.md and benchmark/results.csv.
Metrics: pass on first try, pass after self-healing, attempts, time, tokens, cost, failing checks.
"""
from __future__ import annotations

import csv
import os
import sys
import time

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.pipeline import codegen, docs_ingest, profiler  # noqa: E402
from app.pipeline.llm import LLM  # noqa: E402


def run_target(llm: LLM, t: dict) -> dict:
    token = os.environ.get(t["token_env"], "")
    if not token:
        return {"app": t["name"], "status": f"skipped ({t['token_env']} not set)"}
    t0 = time.time()
    text = open(os.path.join(ROOT, t["docs_file"]), encoding="utf-8").read() if t.get("docs_file") else ""
    docs = docs_ingest.ingest(t.get("docs_url", ""), text)
    prof, pusage = profiler.build_profile(llm, docs["text"], t.get("app_hint", t["name"]), t["base_url"])
    out = codegen.generate_and_test(llm, profile=prof, docs_text=docs["text"], selections={"users": True, "usage": True},
                                    base_url=t["base_url"], secrets={"api_token": token}, on_event=lambda e: None)
    final = out["attempts"][-1]["report"]
    users = next((c["detail"] for c in final["checks"] if c["id"] == "fetch_users"), "")
    return {
        "app": t["name"], "status": "ok",
        "profile_confidence": prof.get("overall_confidence"),
        "needs_review": ", ".join(prof.get("needs_review", [])) or "-",
        "first_try_pass": out["attempts"][0]["passed"], "final_pass": out["passed"], "attempts": len(out["attempts"]),
        "seconds": round(time.time() - t0, 1),
        "tokens_in": out["tokens"]["input_tokens"] + pusage["input_tokens"],
        "tokens_out": out["tokens"]["output_tokens"] + pusage["output_tokens"],
        "cost_usd": round(out["tokens"]["cost_usd"] + pusage["cost_usd"], 4),
        "records": users,
        "failing_checks": ", ".join(c["id"] for c in final["checks"] if c["status"] == "fail") or "-",
    }


def main() -> None:
    llm = LLM()
    targets = yaml.safe_load(open(os.path.join(ROOT, "benchmark", "targets.yaml"))) or []
    rows = []
    for t in targets:
        print(f"> {t['name']} ...", flush=True)
        try:
            rows.append(run_target(llm, t))
        except Exception as e:  # noqa: BLE001
            rows.append({"app": t["name"], "status": f"error: {e}"})
        print("  ", rows[-1])
    cols = ["app", "status", "profile_confidence", "needs_review", "first_try_pass", "final_pass", "attempts",
            "seconds", "tokens_in", "tokens_out", "cost_usd", "records", "failing_checks"]
    with open(os.path.join(ROOT, "benchmark", "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if r.get("status") == "ok"]
    with open(os.path.join(ROOT, "benchmark", "results.md"), "w") as f:
        f.write(f"# Benchmark results\n\nModel: {llm.describe()}\n\n")
        f.write("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n")
        for r in rows:
            f.write("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |\n")
        if ok:
            f.write(f"\n**First-try pass rate:** {sum(r['first_try_pass'] for r in ok)}/{len(ok)}  \n"
                    f"**Pass rate after self-healing:** {sum(r['final_pass'] for r in ok)}/{len(ok)}  \n"
                    f"**Average time:** {sum(r['seconds'] for r in ok) / len(ok):.1f}s  \n")
    print("\nWrote benchmark/results.md and benchmark/results.csv")


if __name__ == "__main__":
    main()
