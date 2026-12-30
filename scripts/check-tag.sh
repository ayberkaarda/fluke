#!/bin/sh
# Fails if a tag does not point to this commit any more.
#
#   sh scripts/check-tag.sh OWNER/REPOSITORY TAG COMMIT
set -eu
now=$(gh api "repos/$1/commits/refs/tags/$2" --jq .sha)
if [ "$now" != "$3" ]; then
    echo "$2 was moved: $3 was tested, and now it is $now" >&2
    exit 1
fi
