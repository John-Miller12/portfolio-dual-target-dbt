"""Ask each platform's AI query layer the questions in nl_questions.yml and
check its answers against a direct semantic query (design 03, "NL check").

    uv run --env-file .env python checks/nl_check.py snowflake|databricks [--only ID] [--show-sql]

A stub, to be revisited in phase 5, where the questions become the golden
questions and the answers are compared with the golden answers seed, so the
two platforms are compared through one shared answer set.

The platform clients live in `platforms/`, shared with the side-by-side app
(design 04, A3): Cortex Analyst as SVC_MCP on Snowflake, Genie as svc_mcp on
Databricks, each with its secret typed in per session (security standard X11).
Answers are compared by value with `platforms.normalize`. Exits non-zero on
any mismatch.
"""

import argparse
import sys
from pathlib import Path

import yaml

# The check imports the product's code from the repo root (design 04, A3), and
# keeps its documented command, which runs it as a script from checks/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from platforms import PLATFORMS, normalize  # noqa: E402

QUESTIONS = yaml.safe_load((Path(__file__).parent / "nl_questions.yml").read_text())["questions"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=PLATFORMS)
    parser.add_argument("--only", help="run one question, by id")
    parser.add_argument("--show-sql", action="store_true", help="print the generated SQL for every question")
    args = parser.parse_args()

    questions = [q for q in QUESTIONS if args.only in (None, q["id"])]
    if not questions:
        sys.exit(f"No question with id {args.only!r}")
    platform = PLATFORMS[args.platform]()

    failures = []
    for q in questions:
        answer = platform.ask(q["question"])
        if answer.sql is None:
            print(f"FAIL {q['id']}: no SQL generated. Reply: {answer.text}")
            failures.append(q["id"])
            continue
        actual = normalize(platform.run(answer.sql))
        expected = normalize(platform.run(platform.expected_sql(q["expected"])))
        ok = actual == expected
        print(f"{'PASS' if ok else 'FAIL'} {q['id']}: {q['question']}")
        if args.show_sql or not ok:
            if answer.interpretation:
                print(f"  understood as: {answer.interpretation}")
            print("  generated SQL:\n    " + answer.sql.strip().replace("\n", "\n    "))
        if not ok:
            print(f"  expected rows: {expected[:5]}{' ...' if len(expected) > 5 else ''}")
            print(f"  actual rows:   {actual[:5]}{' ...' if len(actual) > 5 else ''}")
            failures.append(q["id"])

    if failures:
        sys.exit(f"{len(failures)} of {len(questions)} questions failed: {', '.join(failures)}")
    print(f"All {len(questions)} questions passed.")


if __name__ == "__main__":
    main()
