#!/bin/bash

set -euo pipefail

# Get the absolute path to the repository root (assumes script is in scripts/ directory)
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

validate_inputs() {
    if [ $# -lt 1 ]; then
        echo "Error: Input file path is required" >&2
        echo "Usage: $0 <input_file>"
        echo "Example: $0 $REPO_ROOT/scripts/results/username/public_repo_urls.txt"
        exit 1
    fi

    if [ ! -f "$1" ]; then
        echo "Error: Input file '$1' not found" >&2
        exit 1
    fi
}

check_dependencies() {
    if ! command -v uv &> /dev/null; then
        echo "Error: uv is not installed (https://docs.astral.sh/uv/)" >&2
        exit 1
    fi
}

analyze_repos() {
    local input_file="$1"
    # Extract group name from parent directory of input file
    local group_name
    group_name=$(basename "$(dirname "$input_file")")

    echo "Starting analysis at $(date)"
    echo "Reading repos from: $input_file"
    echo "Group name: $group_name"
    echo "----------------------------------------"

    while IFS= read -r url || [ -n "$url" ]; do
        # Skip empty lines and comments
        if [[ -z "$url" || "$url" =~ ^# ]]; then
            continue
        fi

        echo "Analyzing: $url"
        if output=$(uv run --project "$REPO_ROOT" sosig gh analyze "$url" --group "$group_name" --debug 2>&1); then
            echo "Success: $url"
        else
            echo "Error analyzing $url"
        fi

        echo "$output"
        echo "----------------------------------------"
        sleep 2
    done < "$input_file"

    echo "Analysis complete at $(date)"
}

main() {
    validate_inputs "$@"
    check_dependencies
    analyze_repos "$1"
}

main "$@"
