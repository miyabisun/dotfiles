# ==================================================
# zsh-abbr abbreviations (session scope, version-controlled)
# ==================================================
(( $+functions[abbr] )) || return 0

# dotenvx: run a command with env loaded quietly
abbr -S -q add "dx=dotenvx run -q --"

# docker compose
abbr -S -q add "fig=docker compose"
