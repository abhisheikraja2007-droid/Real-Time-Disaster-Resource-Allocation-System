import argparse
import json
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from geospatial.chennai_network import GRAPHML_PATH, acquire_chennai_network
from geospatial.elevation import attach_elevation_and_flood_priors
from geospatial.graph_validation import validate_real_graph
import osmnx as ox
from scripts.audit_data_leakage import run_audit
from scripts.download_datasets import main as download_main
from scripts.inspect_datasets import main as inspect_main
from scripts.preprocess_datasets import main as preprocess_main
from training.evaluate_classifier import run_evaluation
from training.train_deberta import train as train_deberta
from training.train_urgency_regularized import run_regularized_training


def run_geospatial() -> dict[str, object]:
    graph = acquire_chennai_network()
    elev_stats = attach_elevation_and_flood_priors(graph)
    ox.save_graphml(graph, GRAPHML_PATH)
    return validate_real_graph(graph, elevation_stats=elev_stats)


def main() -> None:
    parser = argparse.ArgumentParser(description="Reproducible Real-Data & Geospatial Upgrade Pipeline")
    parser.add_argument(
        "--step",
        choices=["datasets", "train-nlp", "eval-nlp", "urgency", "geospatial", "all"],
        default="all",
    )
    args = parser.parse_args()

    if args.step in ("datasets", "all"):
        download_main()
        inspect_main()
        preprocess_main()
        audit = run_audit()
        if not audit["passed"]:
            raise RuntimeError("Leakage audit failed; aborting.")

    if args.step in ("train-nlp", "all"):
        train_deberta()

    if args.step in ("eval-nlp", "all"):
        eval_res = run_evaluation(promote_if_passed=True)
        print("OOD Eval Summary:", json.dumps({
            "gate_passed": eval_res["ood_gate_passed"],
            "promoted": eval_res["promoted_to_production"],
            "humaid_macro_f1": eval_res["humaid_unseen_events"]["macro_f1"],
        }))

    if args.step in ("urgency", "all"):
        run_regularized_training()

    if args.step in ("geospatial", "all"):
        geo_report = run_geospatial()
        print("Geospatial Report:", json.dumps({
            "nodes": geo_report["real_node_count"],
            "edges": geo_report["real_edge_count"],
            "valid": geo_report["valid"],
        }))


if __name__ == "__main__":
    main()
