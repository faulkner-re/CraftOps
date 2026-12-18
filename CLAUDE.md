# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Configuration and scripts for a home Minecraft server under version control. There's no build system, test suite or package manager. The repo is edited on macOS but runs on a Linux host: it is cloned to `/home/$USER/GitHub/CraftOps` and run as a systemd service. Runtime requirements (from README): Amazon Corretto 25 and the server JAR.

## Checking changes

There are no tests. Use these syntax checks:

```shell
sh -n start.sh stop.sh                       # POSIX sh syntax (scripts use #!/usr/bin/env sh, so stay POSIX: /bin/sh is dash on Debian/Ubuntu)
python3 -m py_compile get_new_jar.py
systemd-analyze verify minecraft_server.service   # Linux host only
```

Deploying on the server (from README):

```shell
sudo cp minecraft_server.service /etc/systemd/system/minecraft_server.service
sudo systemctl daemon-reload
sudo systemctl enable --now minecraft_server
```

## How the pieces fit together

- **`minecraft_server.service`**: the systemd unit is named `minecraft_server`. It runs `start.sh` as `ExecStart` and `stop.sh` as `ExecStop`, with `User=matt`. `SyslogIdentifier=minecraft_server_1` is only the journal tag, **not** the unit name. Use `minecraft_server` with `systemctl` and `journalctl -u`.
- **`start.sh`**: `exec`s Java with Aikar's G1GC flags and an 8 GB heap (`-Xms`/`-Xmx` set to the same value) against **`prod_server.jar`**. Because of `exec`, the JVM is the service's main process.
- **`prod_server.jar` contract**: the live server JAR is always named `prod_server.jar` in the repo root. Anything that installs or rotates JARs, such as `get_new_jar.py`, must produce that exact name so `start.sh` never has to change. JARs are gitignored (`*.jar`), so they never get committed.
- **`get_new_jar.py`**: currently a stub (just a docstring listing its steps). It will become an interactive updater: choose Mojang or Paper, choose a stable version, download with streaming, verify the hash, and rotate the file into `prod_server.jar`. The full spec is in GitHub issue #1. Use the Python standard library only (nothing gets installed on the server). For Paper, use Fill API v3 (`https://fill.papermc.io/v3/projects/paper`) with a User-Agent header.
- **Hardcoded paths**: `/home/$USER/GitHub/CraftOps` appears in both `start.sh` and the unit file. If the install location changes, update both.
- **`codeofconduct/en_us.txt`**: the server rules players are asked to acknowledge. The file is named by locale, so a translation goes in a new file with that locale's code.
- World and player data files (`eula.txt`, `ops.json`, `whitelist.json`, ban lists, `usercache.json`, logs) are deliberately gitignored. Don't commit them.

## Workflow

Planned work is tracked as GitHub issues on `faulkner-re/CraftOps` (use the `gh` CLI). Issues are written to be detailed enough that a smaller model can implement them directly.
