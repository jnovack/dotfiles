"""Real-HOME startup regression tests; local terminal/cache effects are expected."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parent.parent
VSCODE_SCRIPTS = Path(
    "/Applications/Visual Studio Code.app/Contents/Resources/app/out/vs/"
    "workbench/contrib/terminal/common/scripts"
)
SCRIPT_LINKS = {
    ".zshenv": "shellIntegration-env.zsh",
    ".zprofile": "shellIntegration-profile.zsh",
    ".zshrc": "shellIntegration-rc.zsh",
    ".zlogin": "shellIntegration-login.zsh",
}
# .zshrc uses this fixed path, independently of HOME or inherited ZSH.
OMZ = Path("/Users/jnovack/.oh-my-zsh")
P10K = OMZ / "custom/themes/powerlevel10k"
PROBE = (
    'print -r -- "@@P10K=${+functions[p10k]}"\n'
    'print -r -- "@@VSI=${VSCODE_SHELL_INTEGRATION-unset}"\n'
    'print -r -- "@@PRECMD=${+functions[__vsc_precmd]}"\n'
    'print -r -- "@@PREEXEC=${+functions[__vsc_preexec]}"\n'
    'print -r -- "@@CMDREG=${precmd_functions[(Ie)__vsc_precmd]}"\n'
    'print -r -- "@@EXECREG=${preexec_functions[(Ie)__vsc_preexec]}"\n'
)
PROBE_PATTERN = r"@@(P10K|VSI|PRECMD|PREEXEC|CMDREG|EXECREG)=(\w+)"
OSC = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
CSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
MONITOR_NOISE = re.compile(
    r"(?:\(anon\)|(?:\S*/)?gitstatus_start(?:_p9k_)?):setopt:\d+: "
    r"can't change option: monitor"
)
GITSTATUS_NOISE = re.compile(
    r"\[ERROR\]: gitstatus failed to initialize\.\s+"
    r"Add the following parameter to [^\n]+/\.zshrc for extra diagnostics on error:\s+"
    r"GITSTATUS_LOG_LEVEL=DEBUG\s+"
    r"Restart Zsh to retry gitstatus initialization:\s+exec zsh"
)


@unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
class VSCodeShellIntegration(unittest.TestCase):
    """FIX-VSCSHELL-01: test installed startup components with the real HOME.

    These tests run automatically and can start gpg-agent, rewrite the CA
    bundle, and update oh-my-zsh/p10k caches, like a new terminal does.
    """

    def setUp(self):
        for path in (OMZ / "oh-my-zsh.sh", P10K / "powerlevel10k.zsh-theme",
                     P10K / "internal/p10k.zsh"):
            if not path.is_file():
                self.skipTest(f"required startup component is missing: {path}")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)
        self.cwd = self.tmp / "cwd"
        self.cwd.mkdir()  # dotenv must not encounter a checkout's .env.
        self.user = self.tmp / "user-zdotdir"
        self.user.mkdir()
        (self.user / ".zshrc").symlink_to(REPO / ".zshrc")
        self.probe = self.tmp / "probe.zsh"
        self.probe.write_text(PROBE)

    def run_zsh(self, term_program=None, injection=None, injected=False):
        # Retain HOME and normal terminal settings. Clear only inherited VS Code
        # inputs, TERM_PROGRAM, and SSH/tmux inputs: with SSH_TTY set and TMUX
        # unset, .zshrc auto-attaches tmux, which fails without a tty and trips
        # the startup-output check.
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("VSCODE_")
               and key not in ("TERM_PROGRAM", "SSH_TTY", "SSH_CONNECTION",
                               "SSH_CLIENT", "TMUX")}
        env["ZDOTDIR"] = str(self.user)
        env["USER_ZDOTDIR"] = str(self.user)
        if term_program is not None:
            env["TERM_PROGRAM"] = term_program
        if injection is not None:
            env["VSCODE_INJECTION"] = injection
        if injected:
            scripts = self.tmp / "vscode-zdotdir"
            scripts.mkdir()
            for link, script in SCRIPT_LINKS.items():
                target = VSCODE_SCRIPTS / script
                if not target.is_file():
                    self.skipTest(f"VS Code integration script is missing: {target}")
                (scripts / link).symlink_to(target)
            env["ZDOTDIR"] = str(scripts)
        result = subprocess.run(
            ["zsh", "-i", str(self.probe)], cwd=self.cwd, env=env,
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=60, check=False,
        )
        self.assert_startup_succeeded(result)
        values = dict(re.findall(PROBE_PATTERN, result.stdout))
        self.assertEqual(set(values),
                         {"P10K", "VSI", "PRECMD", "PREEXEC", "CMDREG", "EXECREG"},
                         result.stdout + result.stderr)
        # Powerlevel10k is what unsets the variable. If it did not load (say, an
        # empty ZSH_THEME), the injected case would pass without the repair.
        self.assertEqual(values["P10K"], "1", "Powerlevel10k did not load")
        return result, values

    def assert_startup_succeeded(self, result):
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        # Check residual output, not only exit status: zsh can continue after a
        # startup error. Strip protocol/probe output and only known non-tty noise.
        unexpected = []
        for stream in (result.stdout, result.stderr):
            plain = CSI.sub("", OSC.sub("", stream))
            plain = re.sub(PROBE_PATTERN, "", plain)
            plain = GITSTATUS_NOISE.sub("", plain)
            for line in plain.splitlines():
                line = line.strip()
                if line and not MONITOR_NOISE.fullmatch(line):
                    unexpected.append(line)
        self.assertEqual(unexpected, [], output)

    def assert_no_hooks(self, values):
        for key in ("PRECMD", "PREEXEC", "CMDREG", "EXECREG"):
            self.assertEqual(values[key], "0", values)

    def test_injected_vscode_shell_installs_hooks(self):
        result, values = self.run_zsh("vscode", "1", injected=True)
        self.assertEqual(values["VSI"], "1", values)
        self.assertEqual(values["PRECMD"], "1", values)
        self.assertEqual(values["PREEXEC"], "1", values)
        self.assertGreater(int(values["CMDREG"]), 0, values)
        self.assertGreater(int(values["EXECREG"]), 0, values)
        self.assertIn("\x1b]633;P;HasRichCommandDetection=True\x07", result.stdout)

    def test_plain_shell_is_unchanged(self):
        _, values = self.run_zsh()
        self.assertEqual(values["VSI"], "unset", values)
        self.assert_no_hooks(values)

    def test_vscode_without_injection_is_unchanged(self):
        _, values = self.run_zsh("vscode")
        self.assertEqual(values["VSI"], "unset", values)
        self.assert_no_hooks(values)

    def test_vscode_with_injection_disabled_is_unchanged(self):
        _, values = self.run_zsh("vscode", "0")
        self.assertEqual(values["VSI"], "unset", values)
        self.assert_no_hooks(values)

    def test_non_vscode_with_injection_is_unchanged(self):
        _, values = self.run_zsh("iTerm.app", "1")
        self.assertEqual(values["VSI"], "unset", values)
        self.assert_no_hooks(values)

    def test_injection_without_term_program_is_unchanged(self):
        _, values = self.run_zsh(injection="1")
        self.assertEqual(values["VSI"], "unset", values)
        self.assert_no_hooks(values)

    def test_nested_vscode_shell_does_not_install_hooks(self):
        _, values = self.run_zsh("vscode", "1")
        self.assertEqual(values["VSI"], "1", values)
        self.assert_no_hooks(values)


if __name__ == "__main__":
    unittest.main()
