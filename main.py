import argparse
import sys
import os

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from auditing.team_audit import run_audit
from monitoring.central_collector import main as run_collector
from ai_automation.auto_todo import main as run_auto_todo
from ai_automation.auto_paper import process_zotero_to_s3 as run_auto_paper
from ai_automation.lab_analyst import run_analysis
from predictors.project_health_predictor import predict_health
from predictors.multimodal_failure_analyzer import run_health_check_all
from research_assistant.literature_scout import run_literature_scout
from research_assistant.results_evaluator import run_results_evaluator
from research_assistant.progress_report_drafter import run_progress_report_drafter

def main():
    parser = argparse.ArgumentParser(description="AI Project Watch Unified Task Runner.")
    parser.add_argument(
        "task",
        choices=[
            "team_audit", "collect_stats", "auto_todo", "auto_paper", 
            "lab_analysis", "predict_health", "health_check_all",
            "literature_scout", "evaluate_results", "draft_report", # New task
        ],
        help="The task to run."
    )
    # This is a simplified parser for now. If tasks need args, we'll improve it.
    args, unknown = parser.parse_known_args()

    task_functions = {
        "team_audit": run_audit,
        "collect_stats": run_collector,
        "auto_todo": run_auto_todo,
        "auto_paper": run_auto_paper,
        "lab_analysis": run_analysis,
        "predict_health": predict_health,
        "health_check_all": run_health_check_all,
        "literature_scout": run_literature_scout,
        "evaluate_results": run_results_evaluator,
        "draft_report": run_progress_report_drafter,
    }

    print(f"Running {args.task}...")

    if args.task in task_functions:
        task_functions[args.task]()
    else:
        print(f"Unknown task: {args.task}")
        parser.print_help()

if __name__ == "__main__":
    main()
