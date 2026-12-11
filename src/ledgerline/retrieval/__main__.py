import argparse
import sys

from ledgerline.retrieval import RetrievalError, search


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ledgerline.retrieval")
    parser.add_argument("query")
    parser.add_argument("-k", type=int, default=6)
    args = parser.parse_args(argv)
    try:
        results = search(args.query, args.k)
    except (RetrievalError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1

    def rank(value: int | None) -> str:
        return "-" if value is None else str(value)

    print(f"{'#':>2}  {'key':<36} {'vec':>3} {'kw':>3} {'score':>7}  content")
    for i, r in enumerate(results, start=1):
        first_line = r.content.splitlines()[0][:60] if r.content else ""
        print(
            f"{i:>2}  {r.key:<36} {rank(r.vector_rank):>3} {rank(r.keyword_rank):>3} "
            f"{r.score:>7.4f}  {first_line}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
