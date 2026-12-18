#!/usr/bin/env python3
"""
1 - Prompt Source (Official, Paper, etc)
2 - Select Version
3 - Download Jar
4 - Verify Download
5 - Install Jar
6 - Cleanup
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "CraftOps/1.0 (+https://github.com/faulkner-re/CraftOps)"
BASE_DIR = Path(__file__).resolve().parent
PROD_JAR = BASE_DIR / "prod_server.jar"
PROD_META = BASE_DIR / "prod_server.json"
PREV_JAR = BASE_DIR / "prev_server.jar"
PREV_META = BASE_DIR / "prev_server.json"
PART_FILE = BASE_DIR / ".incoming_server.jar.part"
MAX_CHOICES = 10
CHUNK_SIZE = 1024 * 1024  # 1 MiB
TIMEOUT = 30  # seconds, applied to every network request
JSON_MAX_BYTES = 8 * 1024 * 1024  # upper bound for any API response we parse
MIB = 1024 * 1024

MOJANG_MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
PAPER_PROJECT_URL = "https://fill.papermc.io/v3/projects/paper"
PAPER_BUILDS_URL = PAPER_PROJECT_URL + "/versions/{version}/builds?channel=STABLE"


class CraftOpsError(Exception):
    """A failure with a message for the user. main() prints it without a traceback."""


@dataclass
class Artifact:
    source: str        # "mojang" | "paper"
    version: str       # "26.3"
    build: int | None  # Paper build id; None for Mojang
    url: str
    size: int
    hash_algo: str     # "sha1" | "sha256"
    hash_hex: str

    @property
    def label(self) -> str:
        return format_label(self.source, self.version, self.build)


def format_label(source: str, version: str, build: int | None) -> str:
    text = f"{source} {version}"
    if build is not None:
        text += f" build {build}"
    return text


# ---------------------------------------------------------------- HTTP helpers

def _reason(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    if isinstance(exc, urllib.error.URLError):
        return str(exc.reason)
    return str(exc) or type(exc).__name__


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc


def http_get_json(url: str) -> dict | list:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(JSON_MAX_BYTES + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise CraftOpsError(f"could not reach {_host(url)}: {_reason(exc)}") from exc
    if len(body) > JSON_MAX_BYTES:
        raise CraftOpsError(f"response from {_host(url)} is unexpectedly large")
    try:
        return json.loads(body)
    except ValueError as exc:
        raise CraftOpsError(f"invalid JSON from {_host(url)}") from exc


# ------------------------------------------------------------------ Step 1

def prompt_choice(title: str, options: list[str], default: int = 0) -> int:
    """Show a numbered menu and return the chosen 0-based index."""
    print(title)
    for number, option in enumerate(options, start=1):
        print(f"  {number}) {option}")
    while True:
        answer = input(f"Choice [{default + 1}]: ").strip()
        if not answer:
            return default
        if answer.isascii() and answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer) - 1
        print(f"  Please enter a number from 1 to {len(options)}.")


def prompt_source() -> str:
    choice = prompt_choice(
        "Select a server source:", ["Mojang (Official)", "Paper"], default=0
    )
    return ("mojang", "paper")[choice]


# ------------------------------------------------------------------ Step 2

def read_current_meta() -> dict | None:
    if not PROD_META.exists():
        return None
    try:
        meta = json.loads(PROD_META.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"Warning: {PROD_META.name} is unreadable; ignoring it.")
        return None
    return meta if isinstance(meta, dict) else None


def list_mojang_releases(limit: int) -> list[dict]:
    manifest = http_get_json(MOJANG_MANIFEST_URL)
    releases = [entry for entry in manifest["versions"] if entry["type"] == "release"]
    return releases[:limit]


def resolve_mojang(version_entry: dict) -> Artifact:
    detail = http_get_json(version_entry["url"])
    server = detail.get("downloads", {}).get("server")
    if not server:
        raise CraftOpsError(
            f"Mojang {version_entry['id']} has no server download (too old for this script)"
        )
    return Artifact(
        source="mojang",
        version=version_entry["id"],
        build=None,
        url=server["url"],
        size=int(server["size"]),
        hash_algo="sha1",
        hash_hex=server["sha1"],
    )


def list_paper_stable(limit: int) -> list[tuple[str, dict]]:
    """Return (version, newest STABLE build) pairs, newest version first."""
    index = http_get_json(PAPER_PROJECT_URL)
    ordered = [version for group in index["versions"].values() for version in group]
    stable: list[tuple[str, dict]] = []
    for version in ordered:
        url = PAPER_BUILDS_URL.format(version=urllib.parse.quote(version, safe=""))
        builds = http_get_json(url)
        if builds:
            stable.append((version, max(builds, key=lambda build: build["id"])))
            if len(stable) == limit:
                break
    return stable


def resolve_paper(version: str, build: dict) -> Artifact:
    download_info = build["downloads"]["server:default"]
    return Artifact(
        source="paper",
        version=version,
        build=int(build["id"]),
        url=download_info["url"],
        size=int(download_info["size"]),
        hash_algo="sha256",
        hash_hex=download_info["checksums"]["sha256"],
    )


def select_version(source: str) -> Artifact:
    meta = read_current_meta()
    if meta:
        print(
            "Currently installed: "
            + format_label(
                str(meta.get("source", "unknown")),
                str(meta.get("version", "unknown")),
                meta.get("build"),
            )
        )

    if source == "mojang":
        entries = list_mojang_releases(MAX_CHOICES)
        if not entries:
            raise CraftOpsError("Mojang returned no release versions")
        index = prompt_choice(
            "Select a version:", [entry["id"] for entry in entries], default=0
        )
        return resolve_mojang(entries[index])

    print("Checking Paper for versions with stable builds...")
    stable = list_paper_stable(MAX_CHOICES)
    if not stable:
        raise CraftOpsError("Paper has no versions with stable builds")
    index = prompt_choice(
        "Select a version:",
        [f"{version} (build {build['id']})" for version, build in stable],
        default=0,
    )
    version, build = stable[index]
    return resolve_paper(version, build)


def confirm(artifact: Artifact) -> bool:
    size_mib = artifact.size / MIB
    answer = input(
        f"Install {artifact.label} ({size_mib:.1f} MiB)? [y/N] "
    ).strip().lower()
    return answer in ("y", "yes")


# ------------------------------------------------------------------ Step 3

def _show_progress(done: int, total: int) -> None:
    percent = done * 100 // total if total else 100
    sys.stdout.write(f"\r  {done / MIB:.1f} / {total / MIB:.1f} MiB ({percent}%)")
    sys.stdout.flush()


def download(artifact: Artifact, dest: Path) -> str:
    """Stream the JAR to dest in chunks and return the hex digest of the bytes."""
    digest = hashlib.new(artifact.hash_algo)
    request = urllib.request.Request(artifact.url, headers={"User-Agent": USER_AGENT})
    written = 0
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response, open(
            dest, "wb"
        ) as out:
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                written += len(chunk)
                _show_progress(written, artifact.size)
    except (OSError, http.client.HTTPException) as exc:
        raise CraftOpsError(
            f"could not download from {_host(artifact.url)}: {_reason(exc)}"
        ) from exc
    finally:
        print()
    return digest.hexdigest()


# ------------------------------------------------------------------ Step 4

def verify(artifact: Artifact, path: Path, digest: str) -> None:
    actual_size = path.stat().st_size
    if actual_size != artifact.size:
        raise CraftOpsError(
            f"size mismatch: expected {artifact.size} bytes, got {actual_size}"
        )
    expected = artifact.hash_hex.lower()
    actual = digest.lower()
    if actual != expected:
        raise CraftOpsError(
            f"{artifact.hash_algo} mismatch: expected {expected}, got {actual}"
        )
    if not zipfile.is_zipfile(path):
        raise CraftOpsError("downloaded file is not a valid JAR (zip) archive")


# ------------------------------------------------------------------ Step 5

def install(artifact: Artifact, staged: Path) -> None:
    """Keep one rollback copy of the current JAR and metadata, then swap in the new JAR."""
    if PROD_JAR.exists():
        shutil.copy2(PROD_JAR, PREV_JAR)
    if PROD_META.exists():
        shutil.copy2(PROD_META, PREV_META)

    os.replace(staged, PROD_JAR)
    os.chmod(PROD_JAR, 0o644)

    meta = {
        "source": artifact.source,
        "version": artifact.version,
        "build": artifact.build,
        artifact.hash_algo: artifact.hash_hex,
        "size": artifact.size,
        "url": artifact.url,
        "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    PROD_META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ Steps 3-6

def install_artifact(artifact: Artifact) -> None:
    PART_FILE.unlink(missing_ok=True)  # leftover from an earlier failed run
    try:
        digest = download(artifact, PART_FILE)  # step 3
        verify(artifact, PART_FILE, digest)     # step 4
        install(artifact, PART_FILE)            # step 5
    finally:
        PART_FILE.unlink(missing_ok=True)       # step 6: always clean up


# ------------------------------------------------------------------ Main

def run() -> int:
    source = prompt_source()                    # step 1
    artifact = select_version(source)           # step 2
    if not confirm(artifact):
        print("Not installed. Nothing was changed.")
        return 0
    install_artifact(artifact)                  # steps 3-6
    print(f"Installed {artifact.label} as {PROD_JAR.name}.")
    print("Restart the server to apply: sudo systemctl restart minecraft_server")
    return 0


def main() -> int:
    try:
        return run()
    except CraftOpsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except EOFError:
        print("\nAborted.")
        return 1
    except KeyboardInterrupt:
        print("\nAborted.")
        return 130
    except (KeyError, TypeError, IndexError, ValueError) as exc:
        print(f"Error: unexpected data from the server API ({exc!r})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
