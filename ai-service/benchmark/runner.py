import os
import sys
import argparse

# Add ai-service to python path
AI_SERVICE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if AI_SERVICE_DIR not in sys.path:
    sys.path.append(AI_SERVICE_DIR)

from benchmark.evaluator import BenchmarkEvaluator


def main():
    """CLI Benchmark Automation Entry Point."""
    parser = argparse.ArgumentParser(description="AI Forensic Lab - Benchmark Laboratory Runner")
    parser.add_argument("--models", nargs="+", help="Specific model keys to evaluate (e.g. pytorch_spectral)")
    parser.add_argument("--categories", nargs="+", help="Specific dataset categories to test")
    parser.add_argument("--limit", type=int, default=None, help="Maximum image samples to evaluate per model")
    args = parser.parse_args()

    print("\n=======================================================")
    print(" AI Forensic Lab - Automated Benchmark Laboratory Runner")
    print("=======================================================\n")

    evaluator = BenchmarkEvaluator()
    summary = evaluator.run_benchmark(
        model_keys=args.models,
        categories=args.categories,
        limit=args.limit
    )

    print("\n[Runner] Benchmark execution completed successfully.")
    print(f"[Runner] Best Performing Model: {summary['best_model']['name']}")
    return summary


if __name__ == "__main__":
    main()
