"""python3 tests/test_scripts.py: the three scripts, in made-up repositories. Needs Python 3.9+ and git 2.35+."""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "capability-map"
sys.path.insert(0, str(SKILL / "scripts"))
import capabilities  # noqa: E402
import report  # noqa: E402
import testfiles  # noqa: E402

ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
       "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com"}
TABLE = """
[project]
scan = "cat entries.txt"
product = ["app/**"]
except = ["**/*.test.js"]
[chains]
"Buy it" = ["pay"]
[pay]
name = "Pay"
state = "live"
entries = ["button pay"]
"""


class Repo(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name)
        self.git("init", "-q", "-b", "main")

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.at, env=ENV, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, name, text):
        (self.at / name).parent.mkdir(parents=True, exist_ok=True)
        (self.at / name).write_text(text, encoding="utf-8")

    def commit(self, message="x", **files):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "--short", "HEAD")

    def run_script(self, name, *a):
        r = subprocess.run([sys.executable, str(SKILL / "scripts" / name), *map(str, a)], cwd=self.at, env=ENV, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


class TestFiles(Repo):
    def test_finds_and_counts(self):
        self.write("test_pay.py", "def test_a():\n  pass\nasync def test_b(): pass\ndef helper(): pass\n")
        self.write("web/pay.spec.ts", "test('a', () => {})\n  it.each([1])('b', () => {})\nconst it2 = 1\n")
        self.write("pkg/pay_test.go", "func TestA(t *testing.T) {}\nfunc (s *S) TestB() {}\nfunc FuzzC(f *testing.F) {}\n")
        self.write("src/lib.rs", "fn a() {}\n#[test]\nfn b() {}\n")
        self.write("tests/tools.py", "x = 1\n")
        self.write("src/pay.py", "def test(): pass\n")
        self.write("tsconfig.test.json", "{}")
        self.write("node_modules/a/a.test.js", "test('no', 1)")
        self.commit()
        rows = {r["file"]: r for r in testfiles.listing(self.at)}
        self.assertEqual({k: r["tests"] for k, r in rows.items()}, {"test_pay.py": 2, "web/pay.spec.ts": 2, "pkg/pay_test.go": 3, "src/lib.rs": 1, "tests/tools.py": 0})
        self.assertEqual(rows["tests/tools.py"]["kind"], "helper")
        self.assertTrue(rows["src/lib.rs"]["inside_source"])

    def test_times_only_where_the_file_is_certain(self):
        for f in ("a/test_x.py", "b/test_x.py", "test_y.py"):
            self.write(f, "def test_a(): pass\n")
        self.commit()
        self.write("j.xml", '<testsuites><testcase classname="a.test_x" time="1.5"/><testcase classname="a.test_x.K" time="1"/>'
                            '<testcase file="test_x.py" time="9"/><testcase file="./no.py" time="9"/></testsuites>')
        rows = {r["file"]: r.get("seconds") for r in testfiles.listing(self.at, [self.at / "j.xml"])}
        self.assertEqual(rows, {"a/test_x.py": 2.5, "b/test_x.py": None, "test_y.py": None})

    def test_only_the_approved_files_as_they_were(self):
        self.write("test_a.py", "def test_a(): pass\n")
        self.write("test_b.py", "def test_b(): pass\n")
        self.write("pay.py", "x = 1\n")
        c = self.commit()

        def ask(*files):
            self.write("../delete-%s.json" % self.at.name, json.dumps({"delete": {"commit": c, "files": [{"file": f} for f in files]}}))
            path = self.at.parent / ("delete-%s.json" % self.at.name)
            try:
                return self.run_script("testfiles.py", self.at, "--approved", path)
            finally:
                path.unlink()

        self.assertEqual(ask("test_a.py"), (0, "test_a.py\n"))
        for files, says in ((("pay.py",), "no test file"), (("../x",), "no test file"), ((), "empty")):
            code, out = ask(*files)
            self.assertNotEqual(code, 0)
            self.assertIn(says, out)
        self.write("test_b.py", "def test_b(): assert 1\n")
        code, out = ask("test_a.py", "test_b.py")
        self.assertNotEqual(code, 0)
        self.assertIn("test_b.py: has changed", out)


class TestReport(Repo):
    def setUp(self):
        super().setUp()
        self.write("app/pay.js", "one\n\nthree\n")
        self.write("app/pay.test.js", "test('a', 1)\n")
        self.write("app/old.test.js", "test('b', 1)\n")
        self.commit()
        row = {"tests": 1, "kind": "unit", "proves": "p", "abilities": ["pay"], "verdict": "keep"}
        self.d = {
            "product": "Shop", "title": "T <b>", "lang": "en", "summary": ["s"], "groups": [{"name": "g", "abilities": [{"id": "pay", "name": "Pay", "state": "live", "tested": True, "entries": ["button pay"]}]}],
            "found": [{"entry": "button pay"}, {"entry": "button buy", "same_as": "button pay"}], "engineering": [], "dead": [],
            "objects": [{"name": "Order", "create": ["pay"], "find": "missing", "change": "not needed", "delete": {"by": ["pay"], "but": "late"}}],
            "chains": [{"name": "c", "steps": ["pay"]}], "gaps": [{"what": "w", "evidence": "app/pay.js:3"}], "properties": [], "differentials": [],
            "tests": [{**row, "file": "app/pay.test.js"}, {**row, "file": "app/old.test.js", "verdict": "drop", "why": "app/pay.test.js"}],
            "tests_note": "n", "steps": [{"what": "x", "done": "y"}, {"what": "x2", "done": "y"}]}

    def refused(self, change, says):
        d = copy.deepcopy(self.d)
        change(d)
        no = "\n".join(report.faults(d) or report.against(d, self.at))
        self.assertIn(says, no)

    def test_good_one(self):
        self.write("r.json", json.dumps(self.d))
        code, out = self.run_script("report.py", "r.json", "r.html", "--repo", self.at)
        self.assertEqual(code, 0, out)
        self.assertIn("1 abilities live: 1 tested end to end, 0 partly, 0 not. Test files: 1 keep, 0 merge, 1 drop", out)
        page = (self.at / "r.html").read_text(encoding="utf-8")
        self.assertIn("T &lt;b&gt;", page)
        self.assertNotRegex(page, r"(src|href)=|<script|url\(|@import")
        self.assertEqual(page.count('class="ask"'), 1)
        self.assertGreater(page.index('class="ask"'), page.index('class="steps"'))
        self.assertIn("Shop: do these 2 steps and nothing else: 1. x; 2. x2. No test file is deleted", page[page.index('class="ask"'):])

    def test_refuses(self):
        ability = lambda d: d["groups"][0]["abilities"][0]
        for change, says in (
            (lambda d: d["found"].append({"entry": "cron x"}), "cron x: found, and neither"),
            (lambda d: ability(d)["entries"].append("button y"), "button y: in the table, and not in found"),
            (lambda d: d["chains"][0].update(steps=[]), "in no chain"),
            (lambda d: d["objects"][0].update(find=[]), "find is empty"),
            (lambda d: d["tests"].pop(), "app/old.test.js: a test file that the report does not list"),
            (lambda d: d["tests"][1].update(why=""), "needs a reason"),
            (lambda d: d["tests"][1].update(verdict="merge"), "into must name"),
            (lambda d: d["tests"][1].update(file="app/*.js"), "only what stays"),
            (lambda d: d["tests"][0].update(tests=5), "5 tests here, 1 in the repository"),
            (lambda d: d["tests"][0].update(proves=""), "proves is empty"),
            (lambda d: d["gaps"][0].update(evidence="app/pay.js:2"), "nothing stands on this line"),
            (lambda d: d["gaps"][0].update(evidence="app/none.js:1"), "not there"),
            (lambda d: d["gaps"][0].update(evidence="0123abc"), "no commit"),
            (lambda d: d["gaps"][0].update(evidence="I think so"), "name a file:line or a commit"),
            (lambda d: d.update(lang="fr"), "No words for the language 'fr'"),
        ):
            with self.subTest(says):
                self.refused(change, says)

    def test_nothing_outside_the_folders_is_read(self):
        with tempfile.TemporaryDirectory() as other:
            out = Path(other).resolve() / "secret.json"
            out.write_text('[{"entry": "SECRET"}]\n', encoding="utf-8")
            (self.at / "link.json").symlink_to(out)
            up = os.path.relpath(out, self.at.resolve())
            for name in (str(out), up, "link.json"):
                with self.subTest(name):
                    self.refused(lambda d: d["gaps"][0].update(evidence=f"{name}:1"), "not there")
                    self.write("r.json", json.dumps({**self.d, "found": name}))
                    code, said = self.run_script("report.py", "r.json", "r.html")
                    self.assertNotEqual(code, 0)
                    self.assertIn("in the folder of the report", said)
                    self.assertNotIn("SECRET", said)
                    self.assertFalse((self.at / "r.html").exists())
        self.write("found.json", json.dumps(self.d["found"]))
        self.write("r.json", json.dumps({**self.d, "found": "found.json"}))
        self.assertEqual(self.run_script("report.py", "r.json", "r.html")[0], 0)

    def test_second_report_names_every_file(self):
        d = {"product": "Shop", "title": "t", "numbers": {"before": {"files": 2}, "after": {"files": 1}}, "delete": {"commit": self.git("rev-parse", "HEAD"), "files": [{"file": "app/old.test.js", "why": "w"}]}}
        self.assertEqual(report.faults(d) + report.against(d, self.at), [])
        page = report.page(d)
        self.assertIn("app/old.test.js", page[page.index('class="ask"'):])
        d["delete"]["files"] = [{"file": "app/*.test.js", "why": "w"}]
        self.assertIn("name every file by itself", report.faults(d)[0])

    def test_languages_have_the_same_words(self):
        self.assertEqual(set(report.LABELS["en"]), set(report.LABELS["zh"]))

    def test_example(self):
        d = json.loads((ROOT / "examples" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report.faults(d), [])
        self.assertEqual((ROOT / "examples" / "report.html").read_text(encoding="utf-8"), report.page(d))


class TestCapabilities(Repo):
    def setUp(self):
        super().setUp()
        self.write("capabilities.toml", TABLE)
        self.write("entries.txt", "button pay\n")
        self.write("app/a.js", "1")
        self.first = self.commit()

    def check(self, ok, *a, says=""):
        code, out = self.run_script("capabilities.py", *a)
        self.assertEqual(code == 0, ok, out)
        self.assertIn(says, out)

    def test_table_and_code_agree(self):
        self.check(True, says="1 live, 0 planned, 0 engineering, 1 entries")
        self.write("entries.txt", "button pay\nbutton gift\n")
        self.check(False, says='The code has "button gift"')
        self.write("entries.txt", "GET /x\n")
        self.check(False, says='[pay] lists "button pay"')
        self.write("entries.txt", "")
        self.check(False, says="The scan failed")

    def test_enter_first_then_code(self):
        self.write("capabilities.toml", TABLE + 'planned = ["button gift"]\n')
        self.write("app/a.js", "2")
        self.git("add", "-A")
        self.check(False, "commit", says="Table and code are in one commit")
        self.git("reset", "-q", "app/a.js")
        self.check(True, "commit")
        self.git("commit", "-q", "-m", "enter it")
        self.git("add", "-A")
        self.check(True, "commit")
        for text, ok in (("x", False), ("x\n\nCapability: pay", True), ("x\n\nCapability: none", True), ("x\n\nCapability: pay, nope", False)):
            self.write("../m-" + self.at.name, text)
            path = self.at.parent / ("m-" + self.at.name)
            self.check(ok, "message", path)
            path.unlink()
        self.git("commit", "-q", "-m", "went round the hooks")
        self.check(False, "history", self.first, says="needs a line")

    def test_chains_went_through(self):
        self.write("ran.txt", "GET /\n")
        self.check(False, "ran", "ran.txt", says='no chain really went through "button pay"')
        self.write("ran.txt", "button pay\n")
        self.check(True, "ran", "ran.txt")

    def test_small_toml(self):
        doc = re.search(r"```toml\n(.*?)```", (SKILL / "references" / "linter.md").read_text(encoding="utf-8"), re.S).group(1)
        small = capabilities.small_toml(doc)
        self.assertEqual(small["pay"]["planned"], ["button gift"])
        self.assertEqual(small["engineering"]["cleanup"]["entries"], ["cron cleanup"])
        self.assertEqual(capabilities.small_toml('a = [\n "x#", # c\n \'y\',\n]\nb = "q\\"z"\n'), {"a": ["x#", "y"], "b": 'q"z'})
        for bad in ("a = 1", 'a = "x', "[a", "a", 'a = ["x" "y"]', 'a = "x"\na = "y"'):
            with self.subTest(bad), self.assertRaises(ValueError):
                capabilities.small_toml(bad)
        if capabilities.tomllib:
            for text in (doc, TABLE):
                self.assertEqual(capabilities.small_toml(text), capabilities.tomllib.loads(text))


if __name__ == "__main__":
    unittest.main()
