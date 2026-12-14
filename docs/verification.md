# RC2 verification

Release candidate 0.1.0rc2, December 14, 2026.

- Python 3.13.5, Linux: 43 tests passed with `python -B -m unittest discover -s tests -v`.
- The reproducible demo records a refusal at a synthetic 2% quota, then a first-attempt REVISE and second-attempt PASS across a ledger reopen. These are fixture inputs, not real model runs or reviews.
- The actual generated HTML report was rendered in headless Chromium at 1100px and 390px widths. The expected result, three seats, two attempts and no horizontal overflow were checked. The desktop screenshot is included. Local file navigation is blocked by the test environment; the verified generated HTML content was supplied directly to the renderer with all network requests blocked.
- No runtime third-party Python dependency. No independent reviewer, real-world adoption, Windows/macOS qualification or public release yet established.

The report is not an approval to publish or deploy. Source integrity can be checked against SOURCE_SHA256.json; it excludes itself.
