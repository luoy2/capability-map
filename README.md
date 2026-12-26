# capability-map

A skill for coding agents. It lists what your product can do, looks at every test file you have, and shows which abilities are really tested from
the real entry to the real result. Hundreds of tests can pass while none of them does that.

You get one page, on your phone or your computer:

![A report about an invented library: 7 of 15 abilities are tested end to end, then the worst gaps and the table of abilities](examples/report.png)

The page holds:

- what the product can do, in your customers' words, with every page, button, address and command behind it
- the worst gaps, each with the line or commit that shows it
- **every test file, with what it really proves**: end to end, property, differential or unit, how long it takes if that is known, and whether to keep, merge or drop it, with the reason
- the business chains, property tests and differential tests that are missing
- one approval at the end, which names exactly what will be done

The whole example is in [examples/report.html](examples/report.html). The product in it is invented.

## What happens, and what does not

1. **Report.** The agent only reads. It changes nothing in your repository and runs nothing of it. Before it opens other agents it says how many (ten for up to 80 test files) and
   asks once. Say no, and it does the work alone, one search after the other.
2. **You approve, or you say what is wrong.** You then get the whole page again.
3. **Build.** Only the approved steps: a table `capabilities.toml`, a checker that refuses a button, command or address that is not in it, and the missing tests.

**No test file is deleted without an approval that names it.** Cutting old tests is a second report, after the new tests stand. A script refuses to go on if a
file has changed since you approved.

## Install

```
npx skills add luoy2/capability-map
```

Or copy the folder `skills/capability-map` into `~/.claude/skills/` (Claude Code) or `~/.agents/skills/` (Codex). Then ask, in any language:

> Map what this product can do and tell me which of our tests really prove it.

The answer comes in your language. English and Chinese pages are built in; for others the agent translates the headings.

You need git, and Python 3.9 or newer. The scripts use nothing but the standard library and send nothing anywhere. If [Musagetes](https://github.com/luoy2/musagetes) is
connected, the report goes to your phone and you answer by talking over it. Without it you get the file, and the agent asks in the conversation.

## What it cannot do

- It judges tests by reading them. Times come from your CI if you have JUnit files, else the page says that they are not known.
- The checker sees a new button. It does not see new behaviour behind an old one.
- The agent writes the scanner that finds entries in your code, for your project. Try it with one deliberate addition of every kind.

## Development

`python3 tests/test_scripts.py` tests the three scripts in made-up repositories. After a change to the look, run `report.py` on `examples/report.json` again.

MIT, see [LICENSE](LICENSE).
