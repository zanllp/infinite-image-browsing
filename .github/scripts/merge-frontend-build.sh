#!/usr/bin/env bash
set -euo pipefail

repo="repos/${GITHUB_REPOSITORY:?}"
pr="$repo/pulls/${PR:?}"
branch=automation/frontend-bundle
[[ "$HEAD_SHA" =~ ^[0-9a-f]{40}$ && "$EXPECTED_TREE" =~ ^[0-9a-f]{40}$ ]]

verify_pr() {
  gh api "$pr" | jq -e --arg branch "$branch" '
    .state == "open" and .draft == false and
    .user.type == "Bot" and .user.login == env.PUBLISHER and
    .base.repo.full_name == env.GITHUB_REPOSITORY and .base.ref == "main" and
    .head.repo.full_name == env.GITHUB_REPOSITORY and .head.ref == $branch and
    .head.sha == env.HEAD_SHA' >/dev/null

  # Compare the entire PR tree (including file modes), not just a list of filenames.
  gh api "$repo/git/commits/$HEAD_SHA" | jq -e --arg base "$(git rev-parse HEAD)" '
    [.parents[].sha] == [$base] and .tree.sha == env.EXPECTED_TREE' >/dev/null
}

verify_pr
for workflow in vue_tests.yml python_tests.yml; do
  while true; do
    result=$(gh api -X GET "$repo/actions/workflows/$workflow/runs" \
      -f event=pull_request -f head_sha="$HEAD_SHA" -f branch="$branch" |
      jq -r '[.workflow_runs[] | select(.head_repository.full_name == env.GITHUB_REPOSITORY and
        any(.pull_requests[]; .number == (env.PR | tonumber) and .head.sha == env.HEAD_SHA and
          .base.ref == "main"))][0] |
        if .status == "completed" then .conclusion else "waiting" end')
    case "$result" in
      success) echo "$workflow passed for $HEAD_SHA"; break ;;
      waiting) sleep 10 ;; # The job timeout also bounds the wait for a missing run.
      *) echo "::error::$workflow finished with $result"; exit 1 ;;
    esac
  done
done

verify_pr
# Unrelated main changes are fine. A newer frontend push has its own sync run.
git fetch --no-tags --depth=1 origin refs/heads/main
git diff --quiet HEAD FETCH_HEAD -- vue javascript/index.js \
  .github/workflows/sync_frontend.yml .github/scripts/merge-frontend-build.sh || {
  echo "::error::Frontend or sync inputs changed on main; not merging the old build."
  exit 1
}

gh api -X POST "$pr/reviews" -f event=APPROVE -f commit_id="$HEAD_SHA" --silent
gh api -X PUT "$pr/merge" -f sha="$HEAD_SHA" -f merge_method=squash | jq -e '.merged == true'
