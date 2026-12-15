"""Command-line entry point for ForgeMesh."""

import argparse
import json
import logging
import sys
from dataclasses import replace
from pathlib import Path

from forgemesh.errors import ForgeMeshError
from forgemesh.history import TaskHistory
from forgemesh.orchestrator import Orchestrator, TaskResult
from forgemesh.routing import load_config, provider_factories

logger = logging.getLogger("forgemesh")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": self.formatTime(record),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )


def _configure_logging(verbose: bool) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_JsonFormatter())
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False


def _approval_prompt(result: TaskResult, output: Path | None) -> bool:
    print("\n--- Planner ---\n" + result.outputs["planner"])
    print("\n--- Developer proposal (not applied) ---\n" + result.outputs["developer"])
    print("\n--- Reviewer ---\n" + result.outputs["reviewer"])
    if output is not None:
        print(f"\nApproval will write the Developer proposal to: {output}")
    answer = input("\nApprove this result? [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def _write_approved_output(result: TaskResult, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    destination = output.open("x", encoding="utf-8")
    try:
        with destination:
            destination.write(result.outputs["developer"])
            destination.write("\n")
    except OSError:
        output.unlink()
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forgemesh",
        description="Run a human-supervised Planner → Developer → Reviewer workflow.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="submit and orchestrate a task")
    run.add_argument("task", help="task description")
    run.add_argument("--config", help="TOML configuration path")
    run.add_argument("--provider", choices=("mock", "openai", "ollama"))
    run.add_argument("--model")
    run.add_argument("--database")
    run.add_argument("--output", type=Path, help="create a proposal file after approval")
    run.add_argument("--max-agent-calls", type=int)
    run.add_argument("--token-budget", type=int, help="total completion-token budget")
    run.add_argument("--input-token-limit", type=int)
    run.add_argument("--total-token-budget", type=int)
    run.add_argument(
        "--privacy-policy", choices=("local_only", "cloud_allowed")
    )
    run.add_argument("--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.verbose)
    try:
        config = load_config(
            args.config,
            provider_override=args.provider,
            model_override=args.model,
            database_override=args.database,
            max_agent_calls=args.max_agent_calls,
            output_token_budget=args.token_budget,
            input_token_limit=args.input_token_limit,
            total_token_budget=args.total_token_budget,
            privacy_policy=args.privacy_policy,
        )
        with TaskHistory(config.database) as history:
            orchestrator = Orchestrator(
                config, provider_factories(config), history
            )
            result = orchestrator.run(
                args.task, lambda pending: _approval_prompt(pending, args.output)
            )
            if result.approved and args.output is not None:
                history.set_output_status(result.task_id, "saving")
                try:
                    _write_approved_output(result, args.output)
                except OSError as exc:
                    history.set_output_status(
                        result.task_id, "failed", type(exc).__name__
                    )
                    logger.error("Approved proposal could not be saved: %s", exc)
                    return 1
                history.set_output_status(result.task_id, "saved")
                result = replace(result, output_status="saved")
        logger.info(
            "Task %s: approval=%s output=%s input_tokens=%d output_tokens=%d "
            "estimated_cost_usd=%s",
            result.task_id,
            result.status,
            result.output_status,
            result.input_tokens,
            result.output_tokens,
            result.estimated_cost_usd,
        )
        return 0 if result.approved else 1
    except EOFError:
        logger.error("Approval input closed; task was not approved")
        return 1
    except KeyboardInterrupt:
        logger.error("Interrupted; task was not approved")
        return 130
    except (ForgeMeshError, OSError, ValueError) as exc:
        logger.error("%s: %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
