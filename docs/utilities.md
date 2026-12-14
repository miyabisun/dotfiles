# Optional tools and secrets

Run these commands from the dotfiles checkout after [installation](../README.md).
Application downloads and vault access are separate from `bin/install`.
Checkout sync is the exception: `bin/install` wires it on machines that opt in.

## pen CLI updates

For a private Forgejo release, set `FORGE_BASE_URL` to the HTTPS server URL and export `FORGEJO_TOKEN` with read access to the repository.
The installer uses GitHub when `FORGE_BASE_URL` is unset.

Install or update `~/.local/bin/pen`. The installer skips the download if you already have the latest version.

```bash
bash bin/install-apps --run-step install_pen
```

If pen is broken, download it again without running the installed copy.

```bash
bash bin/install-apps --run-step install_pen --force
```

The installer replaces the file only after the download passes checksum and version checks.

## Antigravity CLI (agy)

`bin/install-apps` installs Google's Antigravity CLI as `~/.local/bin/agy` when no `agy` is on `PATH`:

```bash
bash bin/install-apps --run-step install_agy
```

It follows the official `install.sh`: it reads the platform manifest, downloads the archive, and checks its SHA-512.
It skips the final `agy install`, so `.bashrc` and `.zshrc` stay unchanged; `bin/install` already puts `~/.local/bin` on `PATH`.
A checksum mismatch installs nothing. An installed `agy` updates itself, so the step leaves it alone.
Sign in once with an interactive `agy` session before using headless `agy -p`.

## Agent tools: yomiyasu

[yomiyasu](https://github.com/nanaism/yomiyasu) is an Agent Skill that refines Japanese prose.
Its deterministic linter runs as `yomiyasu-lint`; see `yomiyasu-lint --help` for the options.
Its version belongs to the agent-tools updater in
[home-server](https://github.com/miyabisun/home-server/blob/main/systemd/README.md#agent-tools).
A daily systemd timer follows the upstream's latest release, checks the tool, and goes back on failure.
yomiyasu is linked at `~/.agents/skills/yomiyasu`, which the agents read as `agent/common/skills`; Git ignores the link there.

`bin/install-apps` keeps no versions. When `~/.local/bin/agent-tools-update` exists, it runs the updater once:

```bash
bash bin/install-apps --run-step install_agent_tools
```

Without the updater, the step is skipped.
The updater refuses downgrades, so running `install-apps` again never lowers a version.

## Checkout sync

`sync-checkouts` keeps long-lived checkouts on their upstream branch, like a Git watchtower.
A machine opts in by creating `~/.config/sync-checkouts.list`.
Each line is `<dir><TAB><activation>`. A leading `~/` means `$HOME`.
The activation runs with `sh -c` inside `<dir>` after the checkout moves; `-` means none.

```text
~/projects/miyabisun/dotfiles/master	./bin/install
~/projects/household/knowledge/main	-
```

With the list present, `bin/install` links the `sync-checkouts` command into `~/.local/bin`,
links `sync-checkouts.service` and `.timer` into `~/.config/systemd/user`, and enables the timer.
It runs every four minutes. Without the list, nothing is installed.
To pause syncing, move the list away; `bin/install` would re-enable a merely stopped timer.

Each entry is fetched and fast-forwarded only. Modified tracked files, a detached HEAD,
a missing upstream or a diverged branch skip the entry and leave it untouched.
Untracked files do not block a fast-forward. Git refuses one that would overwrite them.
A failed activation is retried on the next run. Results go to the journal:

```bash
journalctl --user -u sync-checkouts.service -n 20
```

## Rust toolchain

Install development Rust with rustup in the user area (`~/.rustup`, `~/.cargo/bin`).
Each repository's `rust-toolchain.toml` selects its pinned version and components inside it.
Elsewhere the default stable toolchain is used.
The shell settings source `~/.cargo/env`, which puts `~/.cargo/bin` before `/usr/bin`.
rustup's cargo then wins over a system `rust` package.
Leave the system package in place; sudo is not needed.

```bash
curl -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh
sh /tmp/rustup-init.sh -y --no-modify-path --profile minimal --default-toolchain stable -c clippy -c rustfmt
rm /tmp/rustup-init.sh
# Install a pinned version per repository first; concurrent auto-install during a build can break it.
(cd <repository> && rustup toolchain install)
cargo --version   # pinned inside the repository, stable elsewhere
```

If a build fails with `can't find crate for std`, run `rustup toolchain uninstall <version>` and install it again.

## Secret management (sec)

`sec` (`~/.local/bin/sec`, linked from [bin/sec](../bin/sec)) manages machine secrets, `.env` files, SSH keys, SSH host configs, and single-file tokens in a private Git repository encrypted with [SOPS](https://github.com/getsops/sops) and [age](https://github.com/FiloSottile/age).

Install `age` and `sops` with `bin/install-apps`:

```bash
bash bin/install-apps --run-step install_age
bash bin/install-apps --run-step install_sops
```

By default, `sec` reads the machine identity at `~/.config/age/keys.txt` (`SOPS_AGE_KEY_FILE`) and the repository at `~/projects/household/secrets` (`SECRETS_REPO`).
Run `sec --help` to see all subcommands.

| Scope | Repository path | Subcommands |
|---|---|---|
| CLI environment (`~/.config/.secrets`) | `cli.env` | `set <KEY> <VALUE>` / `load [--offline]` / `get <KEY>` / `list` / `rm <KEY>` |
| Project `.env` files | `env/<name>.env` | `env save <name> [file]` / `load [--offline] <name> [file]` / `diff [--values] <name> [file]` / `get <name> <KEY>` / `keys <name>` / `list` / `rm <name>` |
| SSH key pairs | `ssh-keys/<name>.{json,pub}` | `ssh-key generate <name>` / `save <name> [filename]` / `load [--offline] <name> [filename]` / `public <name>` / `private <name>` / `list` / `rm <name>` |
| SSH host configs (`~/.ssh/conf.d`) | `ssh-config/<name>.json` | `ssh-config save <name> [file]` / `load [--offline] <name>` / `load-all [--offline]` / `cat <name>` / `list` / `rm <name>` |
| Single-file tokens | `files/<name>.json` | `file save <name> <path>` / `load [--offline] <name> <path>` / `cat <name>` / `list` / `rm <name>` |
| Repository & recipients | `.sops.yaml` | `init [--label <host>]` / `sync` / `verify` / `recipient list` / `add <age1...> [label]` / `rm <age1...>` / `rekey` |

- `sec init` creates `~/.config/age/keys.txt` (`0600`) when missing, writes `.sops.yaml`, and installs a local pre-commit hook that blocks unencrypted secret files.
- `sec load` and the `load` / `load-all` subcommands pull the repository when an upstream branch is configured (pass `--offline` to skip fetching).
- `sec env save` requires unindented `#` comments and single-line `KEY=value` lines compatible with SOPS dotenv; store multi-line blobs with `sec file save`.
- `sec recipient add <age1...> [label]` adds a machine or recovery public key to `.sops.yaml` and runs `sops updatekeys` across every encrypted file.

### Check before restoring an environment file

`sec env diff <name> [file]` compares a local `.env` file with the stored encrypted copy without modifying either side.
By default, output contains key names and counts without secret values.

| Marker | Meaning |
|---|---|
| `-` | Only in the stored copy |
| `+` | Only in the local file |
| `~` | Present in both, with different values |
| `#` | Summary counts |

Exit status is `0` for a match, `1` for differences, and `2` for an error.
Check the result before `sec env load` overwrites a local file.
`--values` (`-v`) also prints secret values; use it only where that output is appropriate.

Quoted multiline values and bare PEM blocks are compared as a whole.
Repeated keys use their first occurrence, matching `sec env get`.
Unparseable assignments such as `KEY = value` produce an error with the line number.
Names resembling unquoted wrapped base64 fragments are counted and hidden as `<withheld>` by default.

