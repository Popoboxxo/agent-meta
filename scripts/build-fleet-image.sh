#!/usr/bin/env bash
# Build the agent-meta fleet image reproducibly.
#
# SOURCE_DATE_EPOCH comes from the last commit date (git %ct), a fixed input:
# the same commit always resolves to the same epoch, so the same tree produces
# the same image ID. The Dockerfile pins the base image by digest as well.
#
# `--load` is intentionally NOT used: BuildKit stamps directory mtimes with the
# wall clock and `--load` cannot be combined with `rewrite-timestamp`
# (unpack conflict). The working pattern exports a docker-format tar with
# rewritten timestamps and loads that tar afterwards. `--provenance=false`
# keeps the iidfile stable across builds.
set -euo pipefail

IMAGE_TAG="${FLEET_IMAGE_TAG:-agent-meta-fleet:local}"
VERIFY=0

usage() {
    cat <<'EOF'
usage: scripts/build-fleet-image.sh [--verify-reproducible]

Builds agent-meta-fleet:local with SOURCE_DATE_EPOCH from the last commit date.
  --verify-reproducible  build twice with --no-cache and compare the image IDs.
Set FLEET_IMAGE_TAG to override the local tag.
EOF
}

for arg in "$@"; do
    case "$arg" in
        --verify-reproducible) VERIFY=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "error: unknown argument: $arg" >&2; usage >&2; exit 2 ;;
    esac
done

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)

cd "$REPO_ROOT"

if ! SOURCE_DATE_EPOCH=$(git log -1 --format=%ct) || [ -z "$SOURCE_DATE_EPOCH" ]; then
    echo "error: cannot determine SOURCE_DATE_EPOCH from the last commit date" >&2
    exit 1
fi
export SOURCE_DATE_EPOCH
printf 'SOURCE_DATE_EPOCH=%s\n' "$SOURCE_DATE_EPOCH"

# build <tar> <iidfile> [--no-cache]
build() {
    local tar_file iidfile nocache
    tar_file=$1
    iidfile=$2
    nocache=${3:-}
    printf 'command: docker buildx build %s--platform linux/amd64 --provenance=false --build-arg SOURCE_DATE_EPOCH=%s --output type=docker,dest=%s,rewrite-timestamp=true,unpack=false,name=%s --iidfile %s .\n' \
        "${nocache:+$nocache }" "$SOURCE_DATE_EPOCH" "$tar_file" "$IMAGE_TAG" "$iidfile"
    # shellcheck disable=SC2086  # nocache is empty or exactly "--no-cache"
    docker buildx build $nocache \
        --platform linux/amd64 \
        --provenance=false \
        --build-arg SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" \
        --output "type=docker,dest=$tar_file,rewrite-timestamp=true,unpack=false,name=$IMAGE_TAG" \
        --iidfile "$iidfile" \
        .
    printf 'image config digest (iidfile): %s\n' "$(cat "$iidfile")"
}

TMP_TAR1=$(mktemp)
TMP_IID1=$(mktemp)
TMP_TAR2=
TMP_IID2=
cleanup() {
    rm -f "$TMP_TAR1" "$TMP_IID1" ${TMP_TAR2:+"$TMP_TAR2"} ${TMP_IID2:+"$TMP_IID2"}
}
trap cleanup EXIT HUP INT TERM

if [ "$VERIFY" -eq 1 ]; then
    TMP_TAR2=$(mktemp)
    TMP_IID2=$(mktemp)
    build "$TMP_TAR1" "$TMP_IID1" --no-cache
    build "$TMP_TAR2" "$TMP_IID2" --no-cache
    ID1=$(cat "$TMP_IID1")
    ID2=$(cat "$TMP_IID2")
    printf 'first image config digest (iidfile):  %s\n' "$ID1"
    printf 'second image config digest (iidfile): %s\n' "$ID2"
    if [ "$ID1" != "$ID2" ]; then
        echo "error: build is not reproducible (image IDs differ)" >&2
        exit 1
    fi
    printf 'reproducible image config digest (iidfile): %s\n' "$ID1"
    docker load -i "$TMP_TAR2"
else
    build "$TMP_TAR1" "$TMP_IID1"
    docker load -i "$TMP_TAR1"
fi
