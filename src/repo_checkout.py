"""
repo_checkout.py

Clones (or updates) an external Git repository into the local `workdir/` folder.
The workdir is listed in .gitignore and is never committed to this repository.

Usage
-----
    python src/repo_checkout.py --repo <url> --branch <branch> [--pat <token>] [--workdir <path>]

Arguments
---------
    --repo      URL or path of the remote repository to clone.
    --branch    Branch to checkout after cloning.
    --pat       (Optional) Personal Access Token for authenticated access.
                For GitHub  : https://github.com/org/repo.git
                For Azure DO: https://dev.azure.com/org/project/_git/repo
    --workdir   (Optional) Local directory to clone into.
                Defaults to ./workdir relative to this script's project root.
"""

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import git
from git import GitCommandError, InvalidGitRepositoryError, Repo


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def inject_pat_into_url(repo_url: str, pat: str) -> str:
    """
    Embed a PAT token into an HTTPS remote URL so that git can authenticate
    without an interactive prompt.

    Examples
    --------
    GitHub  : https://<pat>@github.com/org/repo.git
    Azure DO: https://<pat>@dev.azure.com/org/project/_git/repo
    Generic : https://<pat>@host/path
    """
    parsed = urlparse(repo_url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError(
            f"PAT injection is only supported for HTTP/HTTPS URLs, got: {repo_url!r}"
        )

    # Replace any existing credentials in the URL
    netloc_without_creds = parsed.hostname
    if parsed.port:
        netloc_without_creds = f"{netloc_without_creds}:{parsed.port}"

    authenticated_netloc = f"{pat}@{netloc_without_creds}"

    authenticated_url = urlunparse(
        (
            parsed.scheme,
            authenticated_netloc,
            parsed.path,
            parsed.params,
            parsed.query,
            parsed.fragment,
        )
    )
    return authenticated_url


def safe_display_url(repo_url: str) -> str:
    """Return the URL with the PAT token masked for safe logging."""
    # Replace anything between :// and @ with ***
    return re.sub(r"(https?://)([^@]+)@", r"\1***@", repo_url)


def resolve_clone_target(workdir: Path, repo_url: str) -> Path:
    """
    Derive a sub-folder name from the repository URL so that multiple repos
    can coexist inside workdir without colliding.

    Examples
    --------
    https://github.com/org/my-repo.git  ->  workdir/my-repo
    https://dev.azure.com/org/project/_git/repo  ->  workdir/repo
    """
    name = Path(urlparse(repo_url).path).stem  # strip .git if present
    if not name:
        name = "repo"
    return workdir / name


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def checkout_repo(
    repo_url: str,
    branch: str,
    pat: str | None = None,
    workdir: Path | None = None,
) -> Path:
    """
    Clone *repo_url* at *branch* into *workdir*, optionally using *pat* for auth.

    If the target directory already contains a valid Git repository it is
    updated (fetch + checkout) rather than re-cloned from scratch.

    Parameters
    ----------
    repo_url : str
        Remote repository URL (HTTPS or SSH).
    branch : str
        Branch name to checkout.
    pat : str | None
        Personal Access Token.  When supplied the token is injected into the
        HTTPS URL so the clone is non-interactive.
    workdir : Path | None
        Root working directory.  Defaults to <project_root>/workdir.

    Returns
    -------
    Path
        Absolute path to the cloned repository on disk.
    """
    # Default workdir is two levels up from this file (project root) / workdir
    project_root = Path(__file__).resolve().parent.parent
    if workdir is None:
        workdir = project_root / "workdir"

    workdir.mkdir(parents=True, exist_ok=True)

    # Determine the effective URL (with PAT if supplied)
    effective_url = inject_pat_into_url(repo_url, pat) if pat else repo_url
    display_url = safe_display_url(effective_url)

    target_dir = resolve_clone_target(workdir, repo_url)

    # ---- Update existing clone ----------------------------------------
    if target_dir.exists():
        try:
            repo = Repo(target_dir)
            print(f"[INFO] Existing repo found at '{target_dir}'. Fetching updates...")
            origin = repo.remotes.origin
            # Re-set URL in case it changed (e.g. PAT rotated)
            origin.set_url(effective_url)
            origin.fetch()
            repo.git.checkout(branch)
            repo.git.pull("origin", branch)
            print(f"[OK] Branch '{branch}' updated successfully.")
            return target_dir.resolve()
        except InvalidGitRepositoryError:
            print(
                f"[WARN] '{target_dir}' exists but is not a valid Git repo. "
                "Removing and re-cloning..."
            )
            import shutil
            shutil.rmtree(target_dir)

    # ---- Fresh clone -----------------------------------------------------
    print(f"[INFO] Cloning {display_url} (branch: {branch}) into '{target_dir}' ...")
    try:
        Repo.clone_from(
            effective_url,
            target_dir,
            branch=branch,
            depth=1,           # shallow clone for speed; remove if full history is needed
        )
    except GitCommandError as exc:
        print(f"[ERROR] Clone failed:\n{exc}", file=sys.stderr)
        sys.exit(1)

    print(f"[OK] Repository cloned to '{target_dir}'.")
    return target_dir.resolve()


# ---------------------------------------------------------------------------
# CLI entry-point
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clone an external Git repository into the local workdir.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--repo",
        required=True,
        metavar="URL",
        help="URL (or path) of the remote repository to clone.",
    )
    parser.add_argument(
        "--branch",
        required=True,
        metavar="BRANCH",
        help="Branch name to checkout.",
    )
    parser.add_argument(
        "--pat",
        default=None,
        metavar="TOKEN",
        help=(
            "Personal Access Token for HTTPS authentication. "
            "If omitted the URL is used as-is (SSH keys / public repos)."
        ),
    )
    parser.add_argument(
        "--workdir",
        default=None,
        metavar="PATH",
        help=(
            "Root directory where repos are cloned. "
            "Defaults to <project_root>/workdir."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    workdir = Path(args.workdir) if args.workdir else None

    clone_path = checkout_repo(
        repo_url=args.repo,
        branch=args.branch,
        pat=args.pat,
        workdir=workdir,
    )

    print(f"\nRepository is available at: {clone_path}")


if __name__ == "__main__":
    main()
