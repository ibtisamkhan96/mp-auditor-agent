---
title: Materials Project Auditor
emoji: 🔍
colorFrom: blue
colorTo: indigo
sdk: gradio
app_file: app.py
pinned: false
license: mit
---

# Materials Project Auditor

Give it a material. It investigates that material's records in the
[Materials Project](https://materialsproject.org) the way a careful scientist would, then hands
you an honest verdict: which values you can trust, which you should verify, and whether the
material has ever actually been made.

Every audit fetches fresh, live data from the Materials Project, analyses it, writes the
report, and discards it. Nothing is bundled, nothing is stored between runs.

Run the deterministic checks with just a free
[Materials Project key](https://materialsproject.org/api), no Anthropic key needed:

```bash
pip install -r requirements.txt
export MP_API_KEY=your_free_key
python -m src.cli --audit Fe2O3
```

Real output from that command (shortened):

```
Stable entry: mp-aaaabdgk  (spacegroup R-3c, theoretical: False)
  band gap: 0.00 eV   density: 5.14 g/cm3

[HIGH] (gap_artifact)
  The stable entry reports a band gap of 0.00 eV, but Fe2O3 is an experimentally known
  semiconductor with a gap near 2.2 eV. This is almost certainly a DFT artifact.
  Do not use the computed gap; use an experimental value.

[MEDIUM] (high_hull_entries)
  21 of 25 entries sit more than 0.10 eV/atom above the hull. These are computed
  structures that are very unlikely to be synthesizable.
```

That zero band gap for hematite is not a bug in this project. It is what the database really
returns today, a well known limitation of the DFT method behind the data. Nothing in the
database stops you from quoting it. That is the gap this tool fills.

## Why

Databases like the Materials Project are extraordinary resources, and they are computed, not
measured. Some values are method artifacts. Most entries are polymorphs that have never existed
outside a simulation. Missing properties are silently absent. People grab numbers anyway. The
auditor automates the "wait, should I trust this?" step that a careful scientist runs in their
head.

## What it checks

Six deterministic checks, no LLM involved, every one verifiable by reading the code:

1. **Polymorph ambiguity**: how many entries share the formula, how far their properties spread,
   and which entry is actually the stable one.
2. **Band gap sanity**: the computed gap against a reference list of experimentally known gaps.
   Flags likely DFT artifacts (a "metal" that is really a 2 eV semiconductor) and the routine
   30 to 50 percent PBE underestimation.
3. **Stability**: entries far above the energy hull that are very unlikely to ever be
   synthesized, and entries flagged theoretical.
4. **Has it been made**: text-mined synthesis recipes (with DOIs) plus experimental provenance.
   Distinguishes "made, with recipes", "made, but the recipe dataset missed it", and
   "predicted-only, no experimental evidence at all".
5. **Completeness**: which properties simply are not there. Absence means not computed, not zero.
6. **Value sanity**: physically implausible values, and Voigt/Reuss modulus bounds that disagree
   enough to make the single average misleading.

## The agent on top

A thin LLM layer (Anthropic API, framework-free manual tool loop) plans the checks, interprets
the findings in plain language, and writes a structured audit report with a trust table, which
you can export to Word.

```bash
# full agent (needs ANTHROPIC_API_KEY and MP_API_KEY)
python -m src.cli --ask "Audit TiO2 and tell me exactly which polymorph to cite" --report tio2.docx
```

Or the Gradio app (`python app.py`): paste both keys, ask, watch the live step log,
read the rendered report. Both keys are used only for your request and never stored.

## Live data, nothing stored

Every audit fetches from three endpoints at that moment (`/materials/summary/` sorted by
stability, `/materials/synthesis/`, `/materials/provenance/`), standard library urllib only.
Fetched records live in memory just long enough for the run's checks and report, then they are
gone: audit the same formula tomorrow and you audit tomorrow's database. Within a single run,
repeated tool calls on the same formula reuse the fetched data instead of hammering the API.

## Project layout

```
src/
  knowledge.py   reference experimental gaps + plausibility limits
  mp_client.py   live MP data access, per-run memory cache, nothing stored
  audit.py       the six deterministic checks (the actual engine)
  tools.py       Claude tool schemas + dispatcher
  agent.py       the manual tool-use loop
  report.py      markdown to Word export
  cli.py         checks-only --audit mode and full --ask mode
app.py           Gradio app (bring both keys, never stored)
examples/        captured audit outputs and a sample report
```

## Honest limitations

- The reference gap list covers a few dozen well characterised materials. Outside it, the
  auditor states plainly that no experimental comparison was available.
- The synthesis dataset is text-mined and incomplete. GaAs, one of the most manufactured
  semiconductors in existence, has zero recipes in it. The auditor cross-checks provenance
  references before calling anything predicted-only, and says so when evidence conflicts.
- Audits reflect the database at the moment of the run. Results can legitimately change as
  the Materials Project updates its data.
- This is an auditing aid built on computed data, not ground truth. Verify flagged values
  against experimental literature before using them in design work.

## Part of the Agentic Matter series

Runnable agentic AI tools for materials and engineering, each one an honest deterministic core with a
thin LLM layer on top, by [Ibtisam Ahmed Khan](https://linkedin.com/in/ibtisam-ahmed-khan).
