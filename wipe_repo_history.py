import os
import re
import sys
import shutil
import stat
import subprocess
import urllib.request
import urllib.error


def run_git(args, check=True):
    """Execute a git command in the current working directory."""
    result = subprocess.run(
        ["git"] + args,
        text=True,
        capture_output=True
    )
    if check and result.returncode != 0:
        print(f"\n[Git Error] Command failed: git {' '.join(args)}")
        print(result.stderr.strip())
        sys.exit(1)
    return result


def handle_remove_readonly(func, path, exc_info):
    """Clear read-only attributes on Windows .git packfiles so shutil.rmtree succeeds."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_local_git_folder(repo_dir):
    """Completely delete the local .git directory and all local reflogs/packfiles."""
    git_dir = os.path.join(repo_dir, ".git")
    if os.path.isdir(git_dir):
        shutil.rmtree(git_dir, onerror=handle_remove_readonly)
        print("Local .git directory, reflogs, and commit metadata deleted.")
    else:
        print("No local .git directory found in this folder.")


def parse_github_owner_repo(repo_url):
    """Extract (owner, repo_name) from an HTTPS or SSH GitHub URL."""
    cleaned = repo_url.strip()
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]

    https_match = re.match(r"^https?://github\.com/([^/]+)/([^/]+)$", cleaned)
    if https_match:
        return https_match.group(1), https_match.group(2)

    ssh_match = re.match(r"^git@github\.com:([^/]+)/([^/]+)$", cleaned)
    if ssh_match:
        return ssh_match.group(1), ssh_match.group(2)

    return None, None


def wipe_remote_history_completely(repo_url):
    """
    Delete all secondary branches and tags, then overwrite the default branch
    with a single empty orphan commit so GitHub drops all prior commits, files,
    and timeline entries without triggering default-branch deletion rejection.
    """
    if not os.path.isdir(".git"):
        run_git(["init"])

    remotes = run_git(["remote"], check=False).stdout.splitlines()
    if "origin" in remotes:
        run_git(["remote", "set-url", "origin", repo_url])
    else:
        run_git(["remote", "add", "origin", repo_url])

    print("\nFetching remote branches and tags...")
    ls_remote = run_git(["ls-remote", "--heads", "--tags", "origin"], check=False)
    if ls_remote.returncode != 0:
        print("\n[Error] Could not connect to remote repository. Check URL or GitHub authentication.")
        print(ls_remote.stderr.strip())
        sys.exit(1)

    default_branch = "main"
    symref_out = run_git(["ls-remote", "--symref", "origin", "HEAD"], check=False).stdout
    for line in symref_out.splitlines():
        if line.startswith("ref: refs/heads/"):
            default_branch = line.split("ref: refs/heads/")[1].split("\t")[0].strip()
            break

    secondary_refs = []
    for line in ls_remote.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2:
            ref = parts[1].strip()
            if ref.endswith("^{}"):
                continue
            if ref != f"refs/heads/{default_branch}":
                secondary_refs.append(ref)

    if secondary_refs:
        print(f"Deleting {len(secondary_refs)} secondary branch/tag ref(s)...")
        delete_specs = [f":{ref}" for ref in secondary_refs]
        run_git(["push", "origin"] + delete_specs, check=False)

    print(f"Replacing default branch '{default_branch}' with an empty orphan commit...")
    run_git(["checkout", "--orphan", "_wipe_orphan_branch"])
    run_git(["rm", "-rf", "--cached", "."], check=False)
    run_git(["commit", "--allow-empty", "-m", "Initial commit"])
    run_git(["branch", "-M", default_branch])
    run_git(["push", "-f", "-u", "origin", default_branch])

    print(f"All previous commits, files, and timelines on '{default_branch}' have been overwritten.")


def delete_github_repo_via_api(owner, repo_name, token):
    """Permanently delete the entire repository from GitHub via REST API."""
    api_url = f"https://api.github.com/repos/{owner}/{repo_name}"
    req = urllib.request.Request(
        api_url,
        method="DELETE",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Repo-Wipe-Utility"
        }
    )

    try:
        with urllib.request.urlopen(req) as resp:
            if resp.status == 204:
                print(f"\nRepository '{owner}/{repo_name}' has been permanently deleted from GitHub.")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        print(f"\n[GitHub API Error {e.code}] Failed to delete repository.")
        if e.code in {403, 404}:
            print("Ensure your Personal Access Token has the 'delete_repo' scope and matches the repo owner.")
        print(body)
        sys.exit(1)


def main():
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)

    print("=" * 64)
    print("         GITHUB HISTORY & METADATA WIPE PIPELINE")
    print("=" * 64)
    print(f"Working Directory: {project_root}")

    repo_url = input("\n1. Enter the target GitHub repository URL: ").strip()
    if not repo_url:
        print("Repository URL cannot be empty. Exiting.")
        sys.exit(1)

    owner, repo_name = parse_github_owner_repo(repo_url)
    if not owner or not repo_name:
        print("Invalid GitHub URL format. Expected https://github.com/user/repo.git")
        sys.exit(1)

    print("\n2. Choose Wipe Mode:")
    print("   [1] Wipe ALL commits, files, and timelines (replaces default branch with 1 blank commit)")
    print("   [2] Permanently DELETE the entire repository from GitHub (requires GitHub Token)")
    mode = input("\n   Select mode (1 or 2): ").strip()

    if mode not in {"1", "2"}:
        print("Invalid selection. Exiting.")
        sys.exit(1)

    token = ""
    if mode == "2":
        token = input("   Enter GitHub Personal Access Token (with 'delete_repo' permission): ").strip()
        if not token:
            print("Token is required for permanent repository deletion. Exiting.")
            sys.exit(1)

    print("\n" + "-" * 64)
    print(f"Target Repo : {owner}/{repo_name}")
    print(f"Action      : {'Overwrite remote history with empty commit & delete local .git' if mode == '1' else 'Permanently DELETE repository & local .git'}")
    print(f"Local Files : Your source files on disk will NOT be deleted")
    print("-" * 64)

    confirm = input("\nType 'WIPE' in all caps to execute: ").strip()
    if confirm != "WIPE":
        print("Aborted. Nothing was modified.")
        sys.exit(0)

    if mode == "1":
        wipe_remote_history_completely(repo_url)
        remove_local_git_folder(project_root)
        print("\nDone! All prior files, commits, and timeline entries are wiped from GitHub.")
    else:
        delete_github_repo_via_api(owner, repo_name, token)
        remove_local_git_folder(project_root)
        print("\nDone! The repository and all associated history have been completely erased.")


if __name__ == "__main__":
    main()