# Why SCAR

> Historical motivation for [SCR-1](../spec/SCR-1.md). The current [SCR-2 draft](../spec/SCR-2.md) also addresses how agents read files and validate the dependencies of a proposed edit.

## A cut that feels wrong

A video editor makes a cut. The two shots look fine on their own. The motion is smooth, the framing is good, the colors match. And yet the cut feels wrong.

The usual explanations are about taste: the cut is too early, the camera moved the wrong way, the music did not land. Sometimes that is true. But often the problem is more concrete: something that should have ended at the cut is still there, or something that should have continued was reset.

A caption outlives its shot. An audio tail crosses the cut. A rotating object jumps from one phase to another. A parameter that was supposed to carry over is silently reinitialized. A layer that was visible in the previous segment is still visible in the next one, because nobody told it to stop.

These are not rendering bugs. The renderer did exactly what it was told. They are **state bugs at a boundary**.

## Two failures, not one

When more than one writer edits a persistent document, two different things can go wrong.

The first is **divergence**. Two writers work on the same document, each based on a slightly different version. One write overwrites the other. The human's change disappears without a trace. The undo stack no longer matches the document. The project ends up with two truths: the one on disk and the one in someone's head.

The second is **residue**. A document is made of segments — shots, slides, scenes, steps, assemblies. Each segment has an end state and a start state. If the end state of one segment does not match the start state of the next, the result is a seam: something that should have ended is still active, or something that should have continued was reset, or something that should have changed did not.

Most collaboration systems focus on the first failure. Most quality tools focus on the second, but only after the fact: render the video, look at the frames, and complain. By then the state is already gone. The tool can describe the symptom, but it cannot tell you which boundary failed, which element carried over, or what the intended state was.

SCAR treats both failures as one problem: **the state of a document is not just what it contains, but how it moves across boundaries.**

## Why not a CRDT?

CRDTs and operational transformation address concurrent editing. An application can combine them with ownership checks, history and explicit review. SCR-1 instead assumes a single authority for a logical document and specifies which proposals to accept or reject. The question here is whether an automated change should be accepted at all.

Consider a human who drags a label to a precise position, then asks an agent to "clean up the layout". The agent computes a new position. A last-writer-wins CRDT would keep one position and silently discard the other writer's intent. A human-first protocol rejects the agent's write, records what the agent wanted to do, and lets the human decide: accept, reject, or hand the element over.

That is the tradeoff SCAR makes: **less automatic availability, more explainability, provenance, and reversibility.** It is not a better CRDT. It is a different contract for a different setting.

## The human-first rule

The core rule is simple:

> An agent may not silently overwrite an element a human has claimed.

Ownership is created only when a human writes. An agent write does not create ownership. Ownership persists until the human explicitly hands the element over.

This has three consequences:

1. **The human's work is never silently lost.** An agent that wants to change a human-owned element gets a rejection with the list of foreign IDs.
2. **The agent's work is never silently lost either.** The rejected write becomes a `yielded` record with the intended diff. It can be reviewed, recovered, or replayed.
3. **The conflict is a decision, not an error.** The system does not pretend the conflict did not happen. It surfaces it with enough context for a human or an agent to resolve it.

The alternative — last writer wins — is simpler, and it is what most tools do. It is also why "the AI changed my layout and I don't know why" is such a common experience.

## Three ways a boundary fails

Residue is not one thing. It has three directions:

**Over-carry (the residue proper).** Something that should have ended is still active. A layer outlives its segment. An audio tail crosses a cut. A temporary marker is never removed. The state is too sticky.

**Under-carry (discontinuity).** Something that should have continued is missing or reset. A phase resets between two continuous shots. A camera jumps. A parameter is reinitialized. The state is not sticky enough.

**Stagnation.** Something that should have changed did not. Three shots show the same layout. An action repeats. A narrative beat does not advance. The state is too stable.

The three are duals. Over-carry is "too much state"; under-carry is "too little state"; stagnation is "no new state". A boundary is correct when the declared carry set is satisfied in all three directions.

This is why SCAR does not try to define "clean" globally. Cleanliness is relative to a boundary and a carry set. A hard cut with a deliberate jump is not residue if the jump is declared. A match cut with a continuous object is not stagnation if the continuity is the point.

## What SCR-1 specifies

SCR-1 is the written contract behind SCAR. It defines:

1. **Content and metadata separation.** The document content is the source of truth; revision and ownership live beside it and never enter the content hash.
2. **A write protocol.** Revision, base revision, ownership, conflict codes, force, handover, and flush.
3. **A provenance log.** An append-only record of accepted writes, rejected writes, handovers, undos, and restores, shared by humans and agents.
4. **An exact undo model.** Undo restores a pre-image; it does not reconstruct an inverse operation.
5. **A residue model.** Boundaries, carry sets, three failure modes, and a finding schema.
6. **A deterministic audit.** A pure function that takes a document, boundaries, and carry rules, and returns findings — no mutation, no wall clock, no randomness.
7. **Conformance.** Levels and fixtures, so implementations can be compared.

The individual pieces are not new. Optimistic concurrency, append-only logs, pre-image undo, and linting are all known. What SCR-1 proposes to standardize is the **combination**: a human-first write protocol, a shared provenance log, and a boundary-relative residue model, with a conformance suite that makes the claims testable.

## What it does not do

SCAR does not:

- merge concurrent edits automatically;
- decide what a good cut is;
- replace a renderer, a timeline, or a UI;
- guarantee that a document is semantically correct;
- solve cross-document transactions or distributed consensus.

It reports residue; a human or an agent decides. It rejects a write; the writer can re-read, narrow the operation, ask, or force. It records a conflict; the conflict does not disappear.

## Who should use it

- **AI agent builders** who let an agent edit a persistent document and need to explain, audit, or undo what it did.
- **Collaborative editing researchers** who want a small, testable model of human-first concurrency and boundary residue.
- **Tool authors** who need a contract that fits a timeline, a slide deck, a CAD assembly, or a notebook, without adopting a full collaboration framework.

The domain adapter is small: define what an element is, what a boundary is, and what a carry rule means. The core stays the same.

## The invitation

SCAR is spec-first. The most useful thing you can do is try to break it:

- Find a concurrency interleaving the protocol gets wrong.
- Find a boundary where the three failure modes are insufficient.
- Find a domain where the carry-set model does not fit.
- Write a fixture that a conforming implementation should pass.

A scar is evidence that a boundary did not heal cleanly. The point of SCAR is not to pretend that boundaries are clean. The point is to make the seams visible, testable, and fixable.
