# 0002: Two engines with golden vectors instead of Python in the browser

Status: accepted, 2026-12-30

## Context

The lab moves 1,000 strategies at 60 frames per second and has to answer a slider within a frame. The studies test millions of variants on all cores. Python in the browser would mean a download of many megabytes, and Numba does not run there.

## Decision

There are two engines: one in Python with Numba for the studies, and a small one in TypeScript in a worker for the lab. Vectors with inputs and results are exported from Python and stored in the repository. The TypeScript engine has to reproduce them within a stated tolerance, in Node.js and in the browsers.

## Consequences

- Every formula that the lab uses exists twice. CI fails when the two differ.
- The first load of the lab stays small.
- Methods that only studies need stay in Python.
