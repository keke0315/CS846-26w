#!/bin/bash
# Usage: ./publish_repo.sh <github-username> <repo-name>
# This script creates a local git repo, commits files, and prints instructions to create a GitHub repo and push.

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 <github-username> <repo-name>"
  exit 1
fi

USER=$1
REPO=$2

git init
git add .
git commit -m "Initial commit: microblog app"

echo "Local repo created. To publish to GitHub, run these commands:" 
cat <<EOF
# create remote repo (on GitHub web or using gh)
# using gh CLI:
# gh repo create $USER/$REPO --public --source=. --remote=origin --push

# or manually create an empty repo on GitHub, then:
# git remote add origin git@github.com:$USER/$REPO.git
# git branch -M main
# git push -u origin main
EOF
