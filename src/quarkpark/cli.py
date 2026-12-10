"""QuarkPark command line tools."""

import argparse

from quarkpark.data_cli import analyze_dataset, choose_dataset, fetch_dataset, list_datasets


def main() -> None:
    parser = argparse.ArgumentParser(prog="quarkpark")
    commands = parser.add_subparsers(dest="command", required=True)

    data = commands.add_parser("data", help="list or fetch registered datasets")
    data_commands = data.add_subparsers(dest="data_command", required=True)
    data_commands.add_parser("list", help="list datasets and their available actions")
    fetch = data_commands.add_parser("fetch", help="fetch configured files from a dataset")
    fetch.add_argument("dataset_id", nargs="?")

    analyze = commands.add_parser("analyze", help="run a dataset's configured analysis")
    analyze.add_argument("dataset_id", nargs="?")

    args = parser.parse_args()
    if args.command == "data" and args.data_command == "list":
        list_datasets()
    elif args.command == "data" and args.data_command == "fetch":
        fetch_dataset(choose_dataset(args.dataset_id))
    elif args.command == "analyze":
        analyze_dataset(choose_dataset(args.dataset_id))


if __name__ == "__main__":
    main()
