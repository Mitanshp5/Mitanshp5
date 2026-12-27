#!/usr/bin/env python3
"""Update the profile banner from a temporary checkout, without touching the working tree."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPOSITORY = "https://github.com/Mitanshp5/Mitanshp5.git"
REQUIRED = ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")
GIT = [
    "git", "--no-pager", "-c", "core.hooksPath=/dev/null",
    "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
]


def update_banner(repository: str, environment: dict[str, str], generator: Path | None = None) -> bool:
    missing = [name for name in REQUIRED if not environment.get(name)]
    if missing:
        raise ValueError("Missing Spotify configuration: " + ", ".join(missing))

    # A supplied environment file must not redirect Git into the user's checkout.
    safe_env = {
        key: value for key, value in environment.items()
        if not key.startswith("GIT_") and key not in ("GH_TOKEN", "GITHUB_TOKEN")
    }
    git_env = {key: value for key, value in safe_env.items() if key not in REQUIRED}
    git_env["GIT_TERMINAL_PROMPT"] = "0"
    git_env["GIT_CONFIG_GLOBAL"] = os.devnull
    git_env["GIT_CONFIG_NOSYSTEM"] = "1"
    render_env = dict(safe_env)
    generator = generator or Path(__file__).with_name("generate_banner.py")
    with tempfile.TemporaryDirectory(prefix="profile-banner-") as temporary:
        checkout = Path(temporary) / "repo"

        def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
            return subprocess.run(
                [*GIT, *args], cwd=checkout if checkout.exists() else None,
                env=git_env, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, timeout=120,
            )

        git("clone", "--quiet", "--single-branch", "--branch", "main", "--", repository, str(checkout))
        assets = checkout / "assets"
        if assets.is_symlink() or not assets.is_dir():
            raise ValueError("Invalid assets directory")
        for name in ("banner.svg", "sunflower-cover.jpg", "miles-hero.png"):
            if (assets / name).is_symlink():
                raise ValueError("Symlinked banner asset is not allowed")
        # Execute the locally installed, trusted generator, not code just fetched
        # from the network; point its input assets and output at the temp checkout.
        loader = (
            "import importlib.util, pathlib, sys; "
            "spec = importlib.util.spec_from_file_location('banner', sys.argv[1]); "
            "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); "
            "module.ROOT = pathlib.Path(sys.argv[2]); "
            "module.OUTPUT = module.ROOT / 'assets' / 'banner.svg'; "
            "module.FALLBACK_COVER = module.ROOT / 'assets' / 'sunflower-cover.jpg'; "
            "module.main()"
        )
        subprocess.run(
            [sys.executable, "-I", "-c", loader, str(generator), str(checkout)], cwd=checkout,
            env=render_env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=120,
        )
        result = git("diff", "--quiet", "--", "assets/banner.svg", check=False)
        if result.returncode == 0:
            print("Banner unchanged.")
            return False
        if result.returncode != 1:
            raise RuntimeError("Unable to check banner changes")
        git("add", "--", "assets/banner.svg")
        git(
            "-c", "user.name=Mitansh Prajapati",
            "-c", "user.email=150132923+Mitanshp5@users.noreply.github.com",
            "commit", "--quiet", "-m", "Update Spotify profile banner", "--only", "--", "assets/banner.svg",
        )
        # No force: concurrent edits win, and the next timer run retries from main.
        git("push", "--quiet", "origin", "HEAD:refs/heads/main")
        print("Banner updated and pushed.")
        return True


def main() -> int:
    try:
        update_banner(REPOSITORY, dict(os.environ))
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        # Do not print subprocess output: it might contain credentials or private data.
        print(f"Banner update failed: {type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
