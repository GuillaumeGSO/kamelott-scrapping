import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="kamelott-scrapper",
        description="Scrape Kaamelott quotes from French Wikiquote.",
    )
    parser.add_argument("--update", action="store_true", help="Only re-fetch pages changed since last run.")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress output.")
    args = parser.parse_args()

    verbose = not args.quiet

    if args.update:
        from .scraper import run_update
        added, removed = run_update(verbose=verbose)
        if verbose:
            print(f"\nUpdate complete: +{added} added, -{removed} removed.")
    else:
        from .scraper import run_and_save
        run_and_save(verbose=verbose)

    sys.exit(0)


if __name__ == "__main__":
    main()
