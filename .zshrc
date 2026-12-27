# Enable Powerlevel10k instant prompt. Should stay close to the top of ~/.zshrc.
# Initialization code that may require console input (password prompts, [y/n]
# confirmations, etc.) must go above this block; everything else may go below.
if [[ -r "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh" ]]; then
  source "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh"
fi

# Put Homebrew on PATH before oh-my-zsh loads: the `tmux` plugin (and the
# auto-attach block below) probe for `tmux` at load time, and tmux spawns panes
# as interactive non-login shells that never read ~/.zprofile. shellenv is
# idempotent, so running it here is safe even when .zprofile also ran it.
if [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
elif [[ -x /usr/local/bin/brew ]]; then
  eval "$(/usr/local/bin/brew shellenv)"
fi

# If you come from bash you might have to change your $PATH.
# export PATH=$HOME/bin:/usr/local/bin:$PATH

# Path to your oh-my-zsh installation.
export ZSH="/Users/jnovack/.oh-my-zsh"

# Set name of the theme to load --- if set to "random", it will
# load a random theme each time oh-my-zsh is loaded, in which case,
# to know which specific one was loaded, run: echo $RANDOM_THEME
# See https://github.com/robbyrussell/oh-my-zsh/wiki/Themes
#ZSH_THEME="robbyrussell"
ZSH_THEME="powerlevel10k/powerlevel10k"

# Set list of themes to pick from when loading at random
# Setting this variable when ZSH_THEME=random will cause zsh to load
# a theme from this variable instead of looking in ~/.oh-my-zsh/themes/
# If set to an empty array, this variable will have no effect.
# ZSH_THEME_RANDOM_CANDIDATES=( "robbyrussell" "agnoster" )

# Uncomment the following line to use case-sensitive completion.
# CASE_SENSITIVE="true"

# Uncomment the following line to use hyphen-insensitive completion.
# Case-sensitive completion must be off. _ and - will be interchangeable.
# HYPHEN_INSENSITIVE="true"

# Uncomment the following line to disable bi-weekly auto-update checks.
# DISABLE_AUTO_UPDATE="true"

# Uncomment the following line to automatically update without prompting.
# DISABLE_UPDATE_PROMPT="true"

# Uncomment the following line to change how often to auto-update (in days).
# export UPDATE_ZSH_DAYS=13

# Uncomment the following line if pasting URLs and other text is messed up.
# DISABLE_MAGIC_FUNCTIONS=true

# Uncomment the following line to disable colors in ls.
# DISABLE_LS_COLORS="true"

# Uncomment the following line to disable auto-setting terminal title.
# DISABLE_AUTO_TITLE="true"

# Uncomment the following line to enable command auto-correction.
# ENABLE_CORRECTION="true"

# Uncomment the following line to display red dots whilst waiting for completion.
# COMPLETION_WAITING_DOTS="true"

# Uncomment the following line if you want to disable marking untracked files
# under VCS as dirty. This makes repository status check for large repositories
# much, much faster.
# DISABLE_UNTRACKED_FILES_DIRTY="true"

# Uncomment the following line if you want to change the command execution time
# stamp shown in the history command output.
# You can set one of the optional three formats:
# "mm/dd/yyyy"|"dd.mm.yyyy"|"yyyy-mm-dd"
# or set a custom format using the strftime function format specifications,
# see 'man strftime' for details.
# HIST_STAMPS="mm/dd/yyyy"

# Would you like to use another custom folder than $ZSH/custom?
# ZSH_CUSTOM=/path/to/new-custom-folder

# Which plugins would you like to load?
# Standard plugins can be found in ~/.oh-my-zsh/plugins/*
# Custom plugins may be added to ~/.oh-my-zsh/custom/plugins/
# Example format: plugins=(rails git textmate ruby lighthouse)
# Add wisely, as too many plugins slow down shell startup.
plugins=(
  git
  macos
  docker
  npm
  colorize
  cp
  docker-compose
  dotenv
  git-prompt
  golang
  grc
  history
  mosh
  rsync
  screen
  tmux
  vscode
)

if [[ -d "$ZSH" ]]; then
  source "$ZSH/oh-my-zsh.sh"
fi

# User configuration

# export MANPATH="/usr/local/man:$MANPATH"

# You may need to manually set your language environment
# export LANG=en_US.UTF-8

# Preferred editor for local and remote sessions
# if [[ -n $SSH_CONNECTION ]]; then
#   export EDITOR='vim'
# else
#   export EDITOR='mvim'
# fi

# Compilation flags
# export ARCHFLAGS="-arch x86_64"

# Set personal aliases, overriding those provided by oh-my-zsh libs,
# plugins, and themes. Aliases can be placed here, though oh-my-zsh
# users are encouraged to define aliases within the ZSH_CUSTOM folder.
# For a full list of active aliases, run `alias`.
#
# Example aliases
# alias zshconfig="mate ~/.zshrc"
# alias ohmyzsh="mate ~/.oh-my-zsh"

# To customize prompt, run `p10k configure` or edit ~/.p10k.zsh.
[[ -f ~/.p10k.zsh ]] && source ~/.p10k.zsh
[[ -f ~/.p10k.local.zsh ]] && source ~/.p10k.local.zsh
[[ -f ~/.iterm2_shell_integration.zsh ]] && source ~/.iterm2_shell_integration.zsh

# Powerlevel10k runs `unset VSCODE_SHELL_INTEGRATION` when it loads. VS Code's
# injected script is mid-way through sourcing this file, and returns before
# installing its command hooks when the variable is gone, so Cline in VS Code
# can't see commands finish (FIX-VSCSHELL-01). Set it back for injected shells.
if [[ $TERM_PROGRAM == vscode && $VSCODE_INJECTION == 1 ]]; then
  VSCODE_SHELL_INTEGRATION=1
fi

# $TTY, not $(tty): Powerlevel10k instant prompt (top of this file) redirects
# stdin while zshrc loads, so `tty` prints the literal "not a tty". pinentry-mac
# ignores GPG_TTY, so the console never notices, but pinentry-curses over SSH
# tries to open a file named "not a tty" and signing fails with "No such file
# or directory". zsh sets $TTY from the real terminal at startup.
export GPG_TTY="$TTY"
if command -v gpgconf >/dev/null 2>&1; then
  gpgconf --launch gpg-agent >/dev/null 2>&1 || true
fi
if command -v gpg-connect-agent >/dev/null 2>&1; then
  gpg-connect-agent updatestartuptty /bye >/dev/null 2>&1 || true
fi

# pinentry-mac needs a window server connection, which an SSH session does not
# have, so a passphrase prompt over SSH either draws on the physical console --
# invisible to the remote user -- or fails outright and git aborts the commit.
# One gpg-agent serves every session, but it forwards PINENTRY_USER_DATA from
# the *calling* process, so this selects a terminal pinentry per-request.
#
# Inert unless pinentry-program honors it; see docs/gpg-signing-over-ssh.md.
if [[ -n "$SSH_CONNECTION" ]]; then
  export PINENTRY_USER_DATA=curses
fi

alias generate-password="cat /dev/urandom | LC_CTYPE=C tr -dc '[:alnum:]' | fold -w 32 | head -n 4"

function openssl-cert-check () {
    echo | \
    openssl s_client -servername $1 -connect ${3:-${1}}:${2:-443} 2>/dev/null | \
    openssl x509 -noout -text
}

function openssl-key-match () {
    echo | \
    echo "${1}.key"
    openssl rsa -noout -modulus -in ${1}.key  2> /dev/null | openssl md5
    echo "${1}.crt"
    openssl x509 -noout -modulus -in ${1}.crt 2> /dev/null | openssl md5
}

function dive () {
  if [ -z "$(docker images -q wagoodman/dive:latest 2> /dev/null)" ]; then
    docker pull wagoodman/dive:latest
  fi
  if [ -z "$(docker images -q ${1} 2> /dev/null)" ]; then
    docker pull ${1}
  fi

  docker run --rm -it \
    -v /var/run/docker.sock:/var/run/docker.sock \
    wagoodman/dive:latest ${1}
}

function ghcr-login () {
    source ~/.env
    echo $GHCR_TOKEN | docker login ghcr.io -u jnovack --password-stdin
}

# Change Directory up to the root of the git repository
function cdroot() {
  current_dir=$(pwd)
  while [[ ! -d "$current_dir/.git" && "$current_dir" != "/" ]]; do
    current_dir=$(dirname "$current_dir")
  done
  if [[ -d "$current_dir/.git" ]]; then
    cd "$current_dir"
  else
    echo "No .git directory found in the directory tree."
  fi
}

function psync() {
  rsync -PLarvz -e "ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null" "$@"
}

function exit() {
  # Check if inside a tmux session
  if [[ -n "$TMUX" ]]; then
    echo "Detaching from tmux session..."
    tmux detach
  else
    builtin exit "$@"
  fi
}

if [[ $- =~ i ]] && [[ -z "$TMUX" ]] && [[ -n "$SSH_TTY" ]] && command -v tmux >/dev/null 2>&1; then
  tmux attach-session -t ssh_tmux || tmux new-session -s ssh_tmux
fi

export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"  # This loads nvm
[ -s "$NVM_DIR/bash_completion" ] && \. "$NVM_DIR/bash_completion"  # This loads nvm bash_completion


# Point at the unversioned MacOSX.sdk symlink, not the versioned path xcrun
# returns: a macOS update deletes the old MacOSX<ver>.sdk, which broke `make`
# and clang in every shell opened before the update. Skip if xcrun fails, so
# SDKROOT is never set to a bogus "/MacOSX.sdk".
_sdk="$(xcrun --sdk macosx --show-sdk-path 2>/dev/null)"
[[ -n "$_sdk" ]] && export SDKROOT="${_sdk:h}/MacOSX.sdk"
unset _sdk

if command -v brew >/dev/null 2>&1; then
  # Load azure completions
  [[ -s "$(brew --prefix)/etc/bash_completion.d/az" ]] && . "$(brew --prefix)/etc/bash_completion.d/az"
fi

if command -v go >/dev/null 2>&1; then
  export PATH="$(go env GOPATH)/bin:$PATH"
fi

# graperoot
export PATH="$PATH:$HOME/.dual-graph"

# Open VS Code: if a *.local.code-workspace file exists in the target directory,
# open that instead of the folder so folderOpen tasks (e.g. dual-graph MCP) fire.
function code() {
  local target="${1:-.}"
  if [[ $# -le 1 && -d "$target" ]]; then
    local ws
    ws=$(ls "$target"/*.local.code-workspace 2>/dev/null | head -1)
    if [[ -n "$ws" ]]; then
      command code "$ws" "${@:2}"
      return
    fi
  fi
  command code "$@"
}

export PATH="$HOME/.local/bin:$PATH"

# Commands this repo ships (hostkeys). ~/.zshrc is a symlink into the checkout,
# so follow it (:A) to find bin/ wherever the repo was cloned.
export PATH="$PATH:${${(%):-%x}:A:h}/bin"

_load_ca_bundle() {
    local cert_dir="${HOME}/.certs"
    local bundle="${cert_dir}/.bundle.pem"
    local system_roots="/opt/homebrew/etc/openssl@3/cert.pem"
    [[ -d "$cert_dir" ]] || return
    # Start from the public CA roots (Homebrew's ca-certificates) so tools that
    # honor SSL_CERT_FILE still trust public HTTPS endpoints, then append the
    # local/corporate roots from ~/.certs so internal endpoints also verify.
    # Drop repeats: Homebrew's ca-certificates also imports the roots the
    # macOS System keychain trusts, so a local root in both lands twice, and
    # LibreSSL curl (/usr/bin/curl) then fails every TLS connection with
    # "cert already in hash table". Keyed on the base64 body alone, so line
    # endings or wrapping can't hide a repeat.
    { [[ -f "$system_roots" ]] && cat "$system_roots"; cat "$cert_dir"/*.pem(N) 2>/dev/null; } |
        awk '/-----BEGIN CERTIFICATE-----/ { pem = ""; key = ""; inside = 1 }
             inside { pem = pem $0 "\n"; line = $0; gsub(/[ \t\r]/, "", line); key = key line }
             /-----END CERTIFICATE-----/ { inside = 0; if (!seen[key]++) printf "%s", pem }' > "$bundle"
    [[ -s "$bundle" ]] && export CURL_CA_BUNDLE="$bundle" SSL_CERT_FILE="$bundle"
}
_load_ca_bundle

if [[ -f "$HOME/.zshrc.local" ]]; then
  source "$HOME/.zshrc.local"
fi

# Added by LM Studio CLI (lms)
export PATH="$PATH:/Users/jnovack/.lmstudio/bin"
# End of LM Studio CLI section

