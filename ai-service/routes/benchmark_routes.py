import glob
import json
import os
from fastapi import APIRouter, Body
from typing import Optional, List
from pydantic import BaseModel
from benchmark.evaluator import BenchmarkEvaluator, REPORTS_DIR

router = APIRouter(prefix="/api/benchmark", tags=["Benchmark"])

class BenchmarkPayload(BaseModel):
    models: Optional[List[str]] = None
    categories: Optional[List[str]] = None

@router.get("/summary")
def get_latest_benchmark_summary():
    """Returns the latest saved benchmark evaluation summary, or runs a quick baseline if none exists."""
    report_files = sorted(glob.glob(os.path.join(REPORTS_DIR, "benchmark_*.json")))
    if report_files:
        try:
            with open(report_files[-1], "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass

    evaluator = BenchmarkEvaluator()
    summary = evaluator.run_benchmark(model_keys=["pytorch_spectral"])
    return summary

@router.post("/run")
def trigger_benchmark_run(payload: BenchmarkPayload = Body(...)):
    """Triggers an automated benchmark evaluation run."""
    evaluator = BenchmarkEvaluator()
    summary = evaluator.run_benchmark(model_keys=payload.models, categories=payload.categories)
    return summary
