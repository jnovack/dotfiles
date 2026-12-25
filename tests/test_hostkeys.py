"""Tests for bin/hostkeys against a fake network and a disposable known_hosts.

Run: python3 -B -m unittest discover -s tests -p 'test_hostkeys.py'

Only the function that starts dig and ssh-keyscan is replaced, so nothing here
touches DNS, a real host or ~/.ssh.
"""
import base64
import contextlib
import hashlib
import hmac
import importlib.machinery
import importlib.util
import io
import os
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hostkeys")
_loader = importlib.machinery.SourceFileLoader("hostkeys", SCRIPT)
_spec = importlib.util.spec_from_loader("hostkeys", _loader)
hostkeys = importlib.util.module_from_spec(_spec)
_loader.exec_module(hostkeys)

VIP = "10.0.0.100"


def key(label):
    return base64.b64encode(label.encode()).decode()


class FakeNetwork:
    """A three-node swarm with a VIP, behind a wildcard record like the real one."""

    def __init__(self):
        self.a = {"swarm.oz.local": [VIP], "nas.oz.local": ["10.0.0.9"]}
        for n in (1, 2, 3):
            self.a["swarm-master-0%d.oz.local" % n] = ["10.0.0.10%d" % n]
        self.srv = {"swarm._tcp.oz.local": ["swarm-master-0%d.oz.local" % n for n in (1, 2, 3)]}
        self.cname = {}
        self.wildcard = {"oz.local": [VIP]}
        self.keys = {"10.0.0.10%d" % n: key("new%d" % n) for n in (1, 2, 3)}
        self.keys[VIP] = key("new1")
        self.keys["10.0.0.9"] = key("nas")
        self.dns_down = False
        self.drop_first_scan = set()
        self.queries = []

    def run(self, cmd):
        code, out = 0, []
        if cmd[0] == "dig":
            rtype, name = cmd[-2:]
            self.queries.append(name)
            if self.dns_down:
                code, out = 9, [";; no servers could be reached"]
            elif rtype == "SRV":
                out = ["10 5 2371 %s." % t for t in self.srv.get(name, [])]
            elif rtype == "CNAME":
                out = [self.cname[name] + "."] if name in self.cname else []
            else:
                # Like dig +short: each CNAME target is printed before the address.
                for _ in range(5):
                    if name in self.cname:
                        name = self.cname[name]
                        out.append(name + ".")
                out = out + self.a.get(name, self.wildcard.get(name.partition(".")[2], []))
        else:
            for addr in cmd[cmd.index("-t") + 2:]:
                if addr in self.drop_first_scan:
                    self.drop_first_scan.discard(addr)
                elif addr in self.keys:
                    out.append("%s ssh-ed25519 %s" % (addr, self.keys[addr]))
        return subprocess.CompletedProcess(cmd, code, "".join(l + "\n" for l in out), "")


class HostkeysCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(os.path.realpath(tmp.name), "known_hosts")
        self.net = FakeNetwork()
        for name, value in (("run", self.net.run), ("search_domains", lambda: ["ts.net", "oz.local"])):
            patcher = mock.patch.object(hostkeys, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def save(self, *lines):
        with open(self.path, "w") as fh:
            fh.write("".join(l + "\n" for l in lines))

    def text(self):
        with open(self.path) as fh:
            return fh.read()

    def saved(self, host):
        """Every key saved for a host name."""
        return {l.split()[2] for l in self.text().splitlines()
                if not l.startswith(("#", "@")) and host in l.split()[0].split(",")}

    def refresh(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = hostkeys.main(["-f", self.path] + list(args))
        return code, out.getvalue()


class GroupRefresh(HostkeysCase):
    def test_every_spelling_of_every_member_is_replaced(self):
        names = ["swarm", "swarm.oz.local", VIP]
        for n in (1, 2, 3):
            names += ["swarm-master-0%d" % n, "swarm-master-0%d.oz.local" % n, "10.0.0.10%d" % n]
        # A different old key per line: no line can lean on another to be found.
        self.save(*["%s ssh-ed25519 %s" % (n, key("old-" + n)) for n in names])
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        for name in names:
            self.assertNotIn(key("old-" + name), self.text(), name)
            self.assertTrue(self.saved(name), name)
        self.assertEqual(self.saved("swarm-master-02"), {key("new2")})
        self.assertEqual(self.saved("10.0.0.103"), {key("new3")})

    def test_vip_is_saved_with_the_keys_of_all_members(self):
        # Only the holder's key answers on the VIP. Saving just that one brings
        # the changed-key warning back at the next failover.
        self.refresh("swarm")
        every = {key("new1"), key("new2"), key("new3")}
        for name in ("swarm", "swarm.oz.local", VIP):
            self.assertEqual(self.saved(name), every, name)
        self.assertEqual(self.saved("10.0.0.101"), {key("new1")})

    def test_wildcard_only_names_keep_their_own_keys(self):
        # First real run: cloudkey, nfs and others had no DNS record, *.oz.local
        # answered with the VIP, and their real keys were replaced by the swarm's.
        # Their other entries (the IP, holding the same key) went with them.
        keep = ["cloudkey ssh-ed25519 " + key("cloudkey"),
                "10.0.0.121 ssh-ed25519 " + key("cloudkey"),
                "nfs.oz.local ssh-ed25519 " + key("nfs")]
        self.save(*keep)
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.text().splitlines()[:3], keep)
        self.assertEqual(self.saved("cloudkey"), {key("cloudkey")})
        self.assertIn("only the DNS wildcard answers for them: cloudkey nfs.oz.local", out)

    def test_wildcard_only_name_with_a_swarm_key_is_removed_not_resaved(self):
        self.save("swarm-master-01 ssh-ed25519 " + key("old1"),
                  "retired ssh-ed25519 " + key("old1"))
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.saved("retired"))
        self.assertIn("retired", out.splitlines()[-1])

    def test_output_gives_the_reason_for_each_removed_line(self):
        self.save("# note", "swarm-master-01 ssh-ed25519 " + key("old1"),
                  "10.9.9.9 ssh-ed25519 " + key("old1"))
        out = self.refresh("-n", "swarm")[1]
        self.assertRegex(out, r"remove line 2: swarm-master-01 SHA256:\S+ \(is a target\)")
        self.assertRegex(out, r"remove line 3: 10\.9\.9\.9 SHA256:\S+ \(holds an old key of swarm-master-01\)")

    def test_saved_alias_with_an_unknown_old_key_is_found_through_dns(self):
        # Its CNAME sets it apart from a name only the wildcard answers for.
        self.net.cname = {"portal.oz.local": "swarm.oz.local"}
        self.save("portal.oz.local ssh-ed25519 %s" % key("ancient"))
        self.refresh("swarm")
        self.assertNotIn(key("ancient"), self.text())
        self.assertEqual(len(self.saved("portal.oz.local")), 3)

    def test_name_that_no_longer_resolves_is_removed_by_its_key(self):
        self.save("10.0.0.101 ssh-ed25519 %s" % key("old1"),
                  "10.9.9.9 ssh-ed25519 %s" % key("old1"))
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        self.assertNotIn("10.9.9.9", self.text())
        self.assertRegex(out, r"not saved again .*: 10\.9\.9\.9")

    def test_hashed_entry_is_removed(self):
        salt = b"0123456789abcdefghij"
        digest = hmac.new(salt, b"swarm-master-02", hashlib.sha1).digest()
        self.save("|1|%s|%s ssh-ed25519 %s" % (
            base64.b64encode(salt).decode(), base64.b64encode(digest).decode(), key("old2")))
        self.refresh("swarm")
        self.assertNotIn("|1|", self.text())

    def test_unrelated_lines_are_kept_verbatim(self):
        keep = ["# a comment", "", "github.com ssh-ed25519 " + key("github"),
                "nas.oz.local,10.0.0.9 ssh-ed25519 " + key("nas"),
                "[swarm.oz.local]:2222 ssh-ed25519 " + key("gitea"),
                "@cert-authority *.oz.local ssh-ed25519 " + key("ca")]
        self.save(*keep)
        self.refresh("swarm")
        self.assertEqual(self.text().splitlines()[:len(keep)], keep)
        self.assertFalse([q for q in self.net.queries if "github" in q])

    def test_second_run_changes_nothing(self):
        self.refresh("swarm")
        before = self.text()
        os.path.exists(self.path + ".old") and os.remove(self.path + ".old")
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.text(), before)
        # An unneeded write would overwrite the one good backup.
        self.assertFalse(os.path.exists(self.path + ".old"))
        self.assertNotIn("NEW", out)

    def test_group_without_srv_uses_numbered_names(self):
        self.net.srv = {}
        self.net.a["dns.oz.local"] = ["10.0.0.50"]
        self.net.a["dns-01.oz.local"] = ["10.0.0.51"]
        self.net.a["dns-02.oz.local"] = ["10.0.0.52"]
        self.net.keys.update({"10.0.0.50": key("d1"), "10.0.0.51": key("d1"), "10.0.0.52": key("d2")})
        code, out = self.refresh("dns")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.saved("dns"), {key("d1"), key("d2")})
        self.assertEqual(self.saved("dns-02"), {key("d2")})
        # The wildcard answers for dns-03 too; it must not become a member.
        self.assertFalse(self.saved("dns-03"))


class CnameRefresh(HostkeysCase):
    def test_alias_of_a_group_refreshes_the_whole_group(self):
        # kibana -> portal -> swarm, the VIP. Treating kibana as one machine
        # would leave the VIP with only the current holder's key.
        self.net.cname = {"kibana.oz.local": "portal.oz.local", "portal.oz.local": "swarm.oz.local"}
        self.save(*["%s ssh-ed25519 %s" % (n, key("old-" + n))
                    for n in ("kibana", "portal.oz.local", "swarm", VIP, "swarm-master-03")])
        code, out = self.refresh("kibana")
        self.assertEqual(code, 0, out)
        self.assertNotIn(key("old-")[:4], self.text())
        every = {key("new1"), key("new2"), key("new3")}
        for name in ("kibana", "kibana.oz.local", "portal.oz.local", "swarm", VIP):
            self.assertEqual(self.saved(name), every, name)
        self.assertEqual(self.saved("swarm-master-03"), {key("new3")})

    def test_alias_of_one_host(self):
        self.net.cname = {"files.oz.local": "nas.oz.local"}
        self.save("nas ssh-ed25519 " + key("old"))
        code, out = self.refresh("files")
        self.assertEqual(code, 0, out)
        for name in ("files", "files.oz.local", "nas", "nas.oz.local", "10.0.0.9"):
            self.assertEqual(self.saved(name), {key("nas")}, name)
        self.assertFalse(self.saved("swarm"))

    def test_cname_loop_stops(self):
        self.net.cname = {"a.oz.local": "b.oz.local", "b.oz.local": "a.oz.local"}
        self.net.wildcard = {}
        code, out = self.refresh("a")
        self.assertEqual(code, 2, out)


class SingleHostRefresh(HostkeysCase):
    def test_vip_swaps_one_key_and_keeps_the_other_members(self):
        # swarm-master-02 is rebuilt while 01 holds the VIP, so the VIP itself
        # never offers 02's new key.
        self.save(*["%s ssh-ed25519 %s" % (VIP, key(k)) for k in ("new1", "old2", "new3")],
                  "swarm-master-02 ssh-ed25519 " + key("old2"))
        code, out = self.refresh("swarm-master-02")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.saved(VIP), {key("new1"), key("new2"), key("new3")})
        self.assertEqual(self.saved("swarm-master-02"), {key("new2")})


class Failures(HostkeysCase):
    def assert_untouched(self, *args):
        line = "swarm ssh-ed25519 " + key("old")
        self.save(line)
        code, out = self.refresh(*args)
        self.assertEqual(code, 2, out)
        self.assertEqual(self.text(), line + "\n")
        self.assertFalse(os.path.exists(self.path + ".old"))
        return out

    def test_nothing_answers(self):
        self.net.keys = {}
        self.assertIn("no target answered", self.assert_untouched("swarm"))

    def test_dns_down(self):
        self.net.dns_down = True
        self.assertIn("DNS did not answer", self.assert_untouched("swarm"))

    def test_typo_that_only_matches_the_wildcard(self):
        # Going on would save the VIP with a single member's key.
        self.assertIn("wildcard", self.assert_untouched("swram"))

    def test_unknown_name(self):
        self.assertIn("does not resolve", self.assert_untouched("nope.example.com"))

    def test_down_member_is_flushed_and_reported(self):
        self.save("swarm-master-03 ssh-ed25519 " + key("old3"))
        del self.net.keys["10.0.0.103"]
        code, out = self.refresh("swarm")
        self.assertEqual(code, 1, out)
        self.assertFalse(self.saved("swarm-master-03"))
        self.assertIn("run again when up: 10.0.0.103", out)
        self.assertEqual(self.saved("swarm-master-01"), {key("new1")})

    def test_dropped_connection_is_retried(self):
        self.net.drop_first_scan = {"10.0.0.101"}
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.saved("swarm-master-01"), {key("new1")})


class FileHandling(HostkeysCase):
    def test_dry_run_writes_nothing(self):
        self.save("swarm ssh-ed25519 " + key("old"))
        before = self.text()
        code, out = self.refresh("-n", "swarm")
        self.assertEqual(code, 0, out)
        self.assertIn("DRY RUN", out)
        self.assertEqual(self.text(), before)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["known_hosts"])

    def test_backup_and_mode_are_kept(self):
        self.save("swarm ssh-ed25519 " + key("old"))
        os.chmod(self.path, 0o600)
        before = self.text()
        self.refresh("swarm")
        with open(self.path + ".old") as fh:
            self.assertEqual(fh.read(), before)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_symlink_stays_a_symlink(self):
        real = self.path + ".real"
        with open(real, "w") as fh:
            fh.write("swarm ssh-ed25519 %s\n" % key("old"))
        os.symlink(real, self.path)
        self.refresh("swarm")
        self.assertTrue(os.path.islink(self.path))
        self.assertEqual(len(self.saved("swarm")), 3)

    def test_missing_file_is_created_private(self):
        code, out = self.refresh("swarm")
        self.assertEqual(code, 0, out)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
