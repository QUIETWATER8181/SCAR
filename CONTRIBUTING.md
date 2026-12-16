# Contributing to SCAR

SCAR is a specification project. The specification is the product; the most valuable contribution is a case that makes it more precise.

## What is useful

- **A counterexample.** A concurrency interleaving, a boundary, or a carry rule that the current text gets wrong.
- **A conformance fixture.** A JSON case that pins a behavior. See [`conformance/README.md`](conformance/README.md).
- **An implementation report.** What you implemented, what you had to decide, where the spec was ambiguous.
- **A domain adapter.** What is an element, a boundary, and a carry set for a new kind of document.
- **An editorial fix.** A contradiction, an undefined term, a missing MUST.

## Spec changes

1. Open an issue with the `spec` label.
2. Describe the problem first, the proposal second, and the alternative third.
3. If the change is normative, say which invariant or section it touches.
4. Send a pull request against `spec/SCR-2.md`.

Small editorial fixes can go straight to a pull request. Normative changes should have an issue first.

## Fixtures

1. Open an issue with the `conformance` label, or send a pull request.
2. Include the fixture JSON, a one-paragraph explanation, and the target level.
3. For SCR-2 report any disagreement between the specification and a fixture as a defect. Include a regression test and update the two together. The archived SCR-1 plan retains its original conventions.

## Style

- Use RFC 2119 keywords only when the requirement is normative.
- One requirement per bullet.
- Prefer a concrete example over an abstract description.
- Do not use product names, internal codenames, or vendor-specific terms in the specification.
- Keep examples deterministic: no wall-clock values, no random IDs, no locale-dependent sorting.
- Write in English in `spec/` and `conformance/`. The essay may be translated.

## Commits

- Sign off your commits with `git commit -s` (Developer Certificate of Origin).
- No CLA is required.
- Keep a change focused: one concern per pull request.

## Conduct

Be direct about the text, generous about the person. A specification improves by being challenged, not by being defended.
