# siluman

Claude Code hooks that catch AI-writing tells and force a rewrite.

Ask a language model for an email and you get text with fingerprints all over it: "delve", "testament to", an em dash every other sentence, bullet lists where each item opens with a bolded term, and the inescapable "not just X, but Y". Wikipedia editors keep a field guide to these fingerprints at [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing). siluman turns that guide into an enforcement loop for Claude Code. The rules are injected next to every writing prompt, a linter scans the reply and any prose saved to a file, and anything that still reads like a model gets blocked and rewritten before you see it.

The same preset covers email, messages, essays, research proposals, CVs, and documentation - one
ruleset for daily writing, not a mode you have to pick. A few clarity ideas borrowed from technical
writing (default active voice, name ambiguous referents, avoid noun-pileups) live on in
`writing/user-overrides.md`; an earlier version of this repo shipped a separate, much stricter
ASD-STE100 mode for aerospace-style manuals, retired because it fought normal prose (see
`docs/PLAN.md` for that history).

## Why hooks and not CLAUDE.md

Putting "write like a human" instructions in CLAUDE.md works for a session or two, then drifts. Instructions sitting at the top of a long context lose salience, and the model slides back into its defaults. Hooks take the decision away from the model: a UserPromptSubmit hook injects the rules immediately beside the prompt, where salience is highest, and a Stop hook runs a linter that can mechanically reject the reply. An exit code cannot be talked out of its opinion.

## How it works

```
you: "write a blog post about coffee"
        |
        v
writing-preset-inject  (UserPromptSubmit hook)
  detects writing intent, injects the compact preset (~600 tokens),
  arms the linter for this session
        |
        v
Claude writes
        |
        v
writing-preset-lint  (Stop hook)
  tier 1   hard bans       regex, zero tolerance: em dashes, emoji,
                           bold-term bullets, curly quotes, ...
  tier 2   statistics      tell-word rates vs human baselines,
                           tell clustering, sentence-length burstiness
  tier 3   semantic judge  headless `claude -p` (Haiku) checks what
                           regexes cannot see
        |
   violations? ---yes---> reply blocked with exact quotes,
        |                 Claude rewrites (max 2 retries)
        no
        v
prose with no tells
```

Prose saved to a file takes a second path: the same linter runs as a PostToolUse hook after each
Write or Edit, with tiers 1 and 2 only.

### The gate

`hooks/writing-preset-inject` fires on prompts that look like prose requests: a writing verb (write, draft, rewrite, reply, improve, summarize, ...) plus a prose noun (email, essay, article, blog, message, explanation, CV, resume, research proposal, manual, SOP, ...). It understands Indonesian too (tuliskan, buatkan artikel, susun laporan). It also knows chat phrasing (balas ini, balesin, bikin email, terjemahkan). Bare polish verbs ("polish this", "shorten it") and phrases like "make it sound more professional" trigger without needing a noun at all. "Improve", "expand", "trim" and "make it more X" need a prose noun, because on their own they fire on photo and video edits. "Write a function that parses JSON" does not trigger it, because code nouns veto the match. "document"/"documentation" gets the same veto treatment even though it's also a recognized prose noun: "draft documentation" triggers, "write documentation for this API" doesn't. Add `#hw` to any prompt to force it on.

Writing is rarely one turn, and some skills run a multi-phase clarify-first intake before any prose exists at all. So once a prompt arms the session, it stays armed - re-injecting the preset every turn for salience - through ordinary follow-ups ("make it shorter", "yes, do that", a clarifying answer), not just the first reply. It disarms on a clear pivot to a code-shaped request, after five follow-ups in a row that don't mention writing (`MAX_IDLE_FOLLOWUPS`), when the retry cap releases it, or when the 24-hour-stale flag gets swept.

Background-task notifications inject nothing, and the reply to one isn't linted. Scheduled check-ins ("Check on ...") that involve writing run in files-only mode: prose saved to files is checked, status chat is not. A direct writing request restores the chat check.

### The linter

Three tiers, merged into a single violation list.

Tier 1 is plain regex with zero tolerance, reserved for formatting: any em dash, curly quotes, emoji, horizontal rules, `- **Term:** text` bullets, Title Case headings, a "Conclusion" heading, bold-heavy output.

Tier 2 is statistical, because banning vocabulary outright punishes normal usage; one "crucial" in two pages is human. Each tell word instead carries a baseline rate (expected occurrences per 1,000 words of human text). The observed count gets a Poisson tail probability, and the per-word surprises combine into one composite score using Stouffer's method. The tier also flags clusters of distinct tells inside a 100-word window, and sentence lengths so uniform that no human wrote them.

Tier 3 pipes the reply through a headless `claude -p` call on Haiku with criteria a regex cannot express: unearned significance claims, synonym rotation, hollow parallelism. It fails open. No CLI, a timeout, or garbage output just skips the tier.

A blocked reply goes back to Claude with the offending quotes, and after two rewrites the linter releases the turn rather than trapping the session, reporting whatever is still wrong. Every failure path in both hooks exits 0; a broken linter must never lock up Claude Code.

### Prose saved to files

While a session is armed, prose written to `.md`, `.txt` or `.tex` goes through tiers 1 and 2. The file is already on disk when the hook runs, so a block asks Claude to correct it, up to `max_retries` times per file. For an Edit, only the new text is checked. The linter skips anything inside a `.claude/` folder, README and SKILL-type files, sample data, text under 15 words, and text that is mostly numbers or symbols. It does not see `.docx`, `.html`, or files written by shell commands.

### Clarity rules borrowed from technical writing

`writing/user-overrides.md` also carries three rules adapted from technical-writing discipline
(originally explored here as a separate, much stricter ASD-STE100 mode, then retired): default to
active voice unless the actor is genuinely unknown, name the noun instead of an ambiguous "this"/"it",
and don't stack four or more nouns into one unbroken compound phrase. Matching `(clarity)`-prefixed
criteria in `lint-rules.json`'s semantic judge back these up. Everything else from that experiment,
the controlled vocabulary, banned verb tenses, imperative-only procedures, WARNING/CAUTION/NOTE
structure, was aerospace-manual-specific and fought normal prose, so it didn't survive the merge.

## Install

```sh
git clone https://github.com/topahilangharapan/siluman
cd siluman
./install.sh
```

The script copies the hooks to `~/.claude/hooks/`, the preset and rules to `~/.claude/writing/`, and the refresh skill to `~/.claude/skills/`. It never overwrites an existing `user-overrides.md`. Then register the hooks in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [{ "type": "command", "command": "~/.claude/hooks/writing-preset-inject", "timeout": 5 }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "~/.claude/hooks/writing-preset-lint", "timeout": 60 }] }
    ],
    "PostToolUse": [
      { "matcher": "Write|Edit", "hooks": [{ "type": "command", "command": "~/.claude/hooks/writing-preset-lint", "timeout": 10 }] }
    ]
  }
}
```

Requirements: Claude Code and Python 3.8+ on PATH. Tier 3 spends one extra Haiku call per writing turn; set `semantic_judge.enabled` to `false` in `lint-rules.json` if you'd rather not.

## Configuration

`writing/lint-rules.json` is the linter's whole brain:

- `hard_bans`: name and pattern pairs for tier 1.
- `tell_words`: term, optional variants, and `lambda`, the human baseline per 1,000 words. Raise a lambda to tolerate a word more; delete the entry to stop tracking it.
- `statistics`: composite z threshold, cluster window, burstiness floor.
- `semantic_judge`: enabled flag, model, timeout, and the criteria handed to the judge.
- `max_retries`: rewrites before the linter gives up (default 2).

`writing/user-overrides.md` is appended to every injection and survives preset refreshes. The bundled copy bans em dashes and semicolons outright and adds the active-voice/ambiguous-referent/noun-pileup clarity rules; put your own non-negotiables there too.

`~/.claude/writing/local.json` is optional and never installed or overwritten. Use it to name your own automations that should run in files-only mode, matched as case-insensitive phrases in the prompt:

```json
{ "files_only_prompts": ["my-daily-report"] }
```

## Refreshing the preset

Wikipedia editors keep adding tells as models pick up new habits. The bundled skill (`skills/human-writing-preset-refresh`) re-derives both preset files and the `tell_words` list from the live page. In Claude Code, say "refresh the writing preset". It never touches `hard_bans`, `statistics`, your overrides, or the `(clarity)`-prefixed semantic-judge criteria.

## Try it in a browser

`docs/harness-guide.html` is a self-contained walkthrough with tiers 1 and 2 reimplemented in JavaScript. Paste any text and watch what the linter would flag. Open the file locally, or serve `docs/` with GitHub Pages. It embeds `lint-rules.json`, so run `python3 docs/sync-guide.py` after changing the rules (`--check` tells you if the page is out of date).

## Repo layout

```
hooks/writing-preset-inject               UserPromptSubmit hook: gate, inject, arm
hooks/writing-preset-lint                 Stop + PostToolUse hook: linter
writing/human-writing-preset.md           full AI-tells preset (~2.5k tokens), reference copy
writing/human-writing-preset-compact.md   what actually gets injected (~600 tokens)
writing/lint-rules.json                   tier 1-3 configuration
writing/user-overrides.md                 personal rules, never clobbered by refresh
skills/human-writing-preset-refresh/      skill that regenerates the AI-tells preset from Wikipedia
docs/                                     interactive guide, design plan, plan review
install.sh                                copies everything into ~/.claude
```

## License

The code (hooks, install script, guide pages) is MIT, see [LICENSE](LICENSE). The AI-tells preset
texts (`writing/human-writing-preset*.md` and `skills/human-writing-preset-refresh/assets/`) are
derived from Wikipedia's [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)
and therefore carry its license, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
