import sys
import argparse
from ccat.display.cli import init_platform


def main() -> None:
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11+ required")

    init_platform()

    parser = argparse.ArgumentParser(
        prog="ccat",
        description="CCAT Prep CLI — timed exam simulation and study tool",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # exam subcommand
    subparsers.add_parser("exam", help="Start a full 50-question timed exam (15 minutes)")

    # drill subcommand
    drill_parser = subparsers.add_parser("drill",
        help="Practice questions with immediate feedback")
    drill_parser.add_argument("--cat",
        choices=["numerical", "verbal", "spatial", "logic"],
        default=None,
        help="Filter by category (default: any)")
    drill_parser.add_argument("--diff",
        choices=["easy", "medium", "hard"],
        default=None,
        help="Filter by difficulty (default: any)")
    drill_parser.add_argument("-n", type=int, default=10,
        help="Number of questions (default: 10)")
    drill_parser.add_argument("--timer", action="store_true",
        help="Show per-question elapsed time in header")

    # sprint subcommand
    sprint_parser = subparsers.add_parser("sprint",
        help="Timed category drill with pacing report")
    sprint_parser.add_argument("--cat", required=True,
        choices=["numerical", "verbal", "spatial", "logic"],
        help="Category to drill (required)")
    sprint_parser.add_argument("-n", type=int, default=10,
        help="Number of questions (default: 10)")
    sprint_parser.add_argument("--time", type=int, default=180,
        help="Time limit in seconds (default: 180)")

    # review subcommand
    review_parser = subparsers.add_parser("review",
        help="Review missed questions from a prior session")
    review_parser.add_argument("--session", action="store_true",
        help="Pick a specific session to review (default: most recent)")
    review_parser.add_argument("--all", action="store_true",
        help="Show all sessions in picker (default: last 10)")

    # stats subcommand
    subparsers.add_parser("stats", help="View cross-session analytics dashboard")

    args = parser.parse_args()

    if args.command == "exam":
        from ccat.runners.exam import run_exam
        run_exam()
    elif args.command == "drill":
        from ccat.runners.drill import run_drill
        run_drill(
            category=args.cat,
            difficulty=args.diff,
            count=args.n,
            show_timer=args.timer,
        )
    elif args.command == "sprint":
        from ccat.runners.sprint import run_sprint
        run_sprint(
            category=args.cat,
            count=args.n,
            time_limit=args.time,
        )
    elif args.command == "review":
        from ccat.runners.review import run_review
        run_review(
            use_picker=args.session,
            show_all=getattr(args, 'all', False),
        )
    elif args.command == "stats":
        from ccat.runners.stats import run_stats
        run_stats()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
