#!/bin/bash
# One-time setup. You run this; your Instagram key is typed here only and never shown.
set -e; cd "$(dirname "$0")"; export PATH=/opt/homebrew/bin:$PATH; NAME=${1:-nf-reels}
gh auth status >/dev/null 2>&1 || gh auth login --hostname github.com --git-protocol https --web
U=$(gh api user -q .login); ID=$(gh api user -q .id); REPO=$U/$NAME
echo "This creates a PUBLIC GitHub folder $REPO holding your reels, captions and post times."
read -r -p "Continue? (y/n) " A; case "$A" in [Yy]*) ;; *) echo "Stopped. Nothing was created."; exit 1;; esac
printf "Paste your Instagram access token (it stays hidden), then press Enter: "; read -rs T; echo
T=$(printf %s "$T" | tr -d '[:space:]'); [ -n "$T" ] || { echo "No token entered. Run the script again."; exit 1; }
IG_TOKEN="$T" python3 post.py --key || { echo "Nothing was set up."; exit 1; }
python3 - "$REPO" <<'P'
import json,sys;q=json.load(open('queue.json'))
for i in q['posts']:i['video']=f"https://github.com/{sys.argv[1]}/releases/download/reels/{i['id']}.mp4"
json.dump(q,open('queue.json','w'),indent=1,ensure_ascii=False)
P
printf 'videos/\n*.log\n' > .gitignore; [ -d .git ] || git init -q -b main
git config user.name "$U"; git config user.email "$ID+$U@users.noreply.github.com"; git config credential.helper '!gh auth git-credential'
git add -A; git diff --cached --quiet || git commit -qm "Set up"
gh repo view "$REPO" >/dev/null 2>&1 || gh repo create "$REPO" --public
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$REPO.git"; git push -qu origin main
gh release view reels -R "$REPO" >/dev/null 2>&1 || gh release create reels -R "$REPO" --title reels --notes ""
echo "Uploading reels..."; gh release upload reels videos/*.mp4 -R "$REPO" --clobber
printf %s "$T" | gh secret set IG_TOKEN -R "$REPO"
unset T
echo "DONE. Posting is still paused. Go back to Claude and say: post"
