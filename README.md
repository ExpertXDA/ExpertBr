# ExpertBr

ExpertBr measures source trees in Bridges and renders the results as SVG cards, PNGs, and badges. **1 Br = 90,000 lines.**

## Getting started

Install Python 3.11 or later and Git, then run this from the checkout:

```sh
python -m pip install .
expertbr scan --repo octocat/Hello-World
expertbr studio
```

Studio opens in your browser and stores workspace data locally. Use it to manage projects, compare measurements, and edit cards in English or Russian. Start with [the example workspace](examples/workspace.json) when you need a config for automation.

## CLI

```sh
expertbr scan --path ./project --working
expertbr compare EngineHub/WorldEdit PaperMC/Paper --method source
expertbr convert 90000 --to Br
expertbr history --project my-project
expertbr render --type overview --output dist/overview.svg
expertbr badge --type br --output dist/size.svg
```

Git scans use tracked files at the selected revision. Use `--working` to scan working tree changes. The default method counts physical lines. The `source` method counts production code lines, excluding comments and blank lines. Patch contents have separate counters.

For a workspace with saved measurements, run `expertbr publish` to review the public view and `expertbr publish --approve --site` to write the bundle.

## Documentation

- [Counting rules and ExpertSI units](docs/EXPERTSI.md)
- [Publishing to a GitHub profile and handling private projects](docs/PRIVATE-PUBLISHING.md)
- [Python API](docs/API.md)
- [Security and data handling](docs/SECURITY.md)
- [Development](CONTRIBUTING.md) and [changelog](CHANGELOG.md)

MIT licensed.
