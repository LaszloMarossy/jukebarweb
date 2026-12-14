# Test tracker page

A generated view of `docs/full_system_test_plan.md`: progress per section, every test with its
logged results, and each bug from the plan's Appendix B shown under the test that uncovered it.

- Published artifact: https://claude.ai/artifact/Wf4WMZjGQf9HApA6zs4w8p
  (slug `f02971f3-4b2e-44b2-aa30-09d91e190a55`, private to the owner)
- Source of truth: the master plan. Never edit `index.html` by hand.

**Edition tags (2026-12-14):** every `##` section heading in the plan ends in `{Common}`,
`{Personal}` or `{Venue}` (a `###` inherits its `##` parent's unless it has its own). The page's
edition filter shows an app's own tests plus the shared ones. Tag a new section when you add it.

**To update after a test round:**
1. Edit the master plan: tick the checkbox, add the dated italic result note under the item, and
   for a new bug add a `### Bn · date · platform · title` entry to Appendix B. Its `Found during:`
   must be a phrase from the test's text, and `Regression test:` names the item that now covers it.
2. `python3 docs/test_tracker/build.py` (it prints any bug it couldn't link to a test).
3. Republish `docs/test_tracker/index.html` to the slug above (`publish_files`, `as: index.html`).

`index.html` is generated and git-ignored.
