# Fluke

Is a trading strategy skill or luck? A laboratory that counts the trials, looks for leaks from the future and charges the costs. In work.

This is a tool for learning statistics. It gives no investment advice.

## Development

Needed: [uv](https://docs.astral.sh/uv/) 0.13.9, Node.js 26.15.1, pnpm 12.30.1 and [just](https://just.systems/) 1.60.0.

```sh
just setup
pnpm --dir lab exec playwright install chromium-headless-shell firefox
just check
```

[Decisions](docs/adr) · [Data and its terms](docs/data.md) · [Versions](docs/versions.md)
