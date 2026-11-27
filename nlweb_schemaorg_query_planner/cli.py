"""CLI for NLWeb Schema.org Query Planner."""
import argparse
import json
from .core import NLWebQueryPlanner


def main():
    parser = argparse.ArgumentParser(description="NLWeb Schema.org Query Planner CLI")
    parser.add_argument("query", nargs="?", default="vegan pasta recipes under 30 minutes rated 4.5+")
    args = parser.parse_args()

    planner = NLWebQueryPlanner()
    plan = planner.plan(args.query)
    print(json.dumps({
        "schema_type": plan.schema_type,
        "keywords": plan.keywords,
        "sort_by": plan.sort_by,
        "filters": [f.__dict__ for f in plan.filters],
    }, indent=2))


if __name__ == "__main__":
    main()
