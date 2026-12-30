# 0001: A position is held on the next bar, always

Status: accepted, 2026-12-30

## Context

A signal that is computed at the close of a bar and earns the return of the same bar knows the future. This is the most common mistake in backtests, and it makes almost any rule look good. A library that offers the shift as an option will sooner or later be used without it.

## Decision

A signal at bar *t* may use bars up to *t*. The position from it earns the return from the close of *t* to the close of *t + 1*. The engine does the shift, and there is no option, argument or lower-level function in the public interface that turns it off. Strategies return signals and never see positions or returns of the engine.

The last signal of a series earns nothing, because its next bar does not exist. It is not counted.

## Consequences

- The engine cannot leak by itself. A strategy still can, if it computes its signal from later bars. The look-ahead detector exists for that.
- A rule that trades at the close of the same bar cannot be expressed. This is on purpose.
- The shift is tested by hand-made mutation: without it, tests fail.
