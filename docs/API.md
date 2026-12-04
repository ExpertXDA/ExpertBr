# Python API

```python
from expertbr.core import Analyzer
from expertbr.si import convert, display

report = Analyzer(cache_path=".expertbr/cache.sqlite3").scan(
    {"kind": "local", "location": "./my-project", "working": True},
    exclude=("fixtures/huge/**",),
)
lines = report["totals"]["physical"]
print(display(lines))
assert convert(90000) == 1
```

`Analyzer.scan` accepts a source mapping with kind, location, optional Git ref, and optional relative directory. The working flag switches a local Git source to working-tree mode. Custom extension mappings use a tuple of label and Pygments lexer alias. A progress handler receives the number of candidate files reached. The local report counts files, directories, physical lines, production SLOC, code/comment/blank lines, file categories and patches.

Use `expertbr.models.normalize` to validate a workspace definition. `expertbr.analytics.History` stores private snapshots and `scan_project` records a project measurement. `portfolio(config, history.records(), audience="public")` produces an allowlisted JSON view. Pass that view to `expertbr.render.render_card` or `render_badge`. Use `expertbr.render.png` to rasterize the static SVG at 2×.

`expertbr.public/1` exports include ExpertSI version, method, summary and authorized project rows. Public imports can be validated through `public_from_import`. Treat private reports and state as internal data.

## Implementation

Python separates Git and filesystem access, line counting, history and projection, the renderer and the Studio server. Git snapshots use a raw object stream. The scheduler, CLI and UI share the scanner and private history database. The static Pages distribution uses browser modules for calculation, interactive charts and preview graphics. Studio calls the Python renderer used by the CLI and publication workflow.

Pygments supplies tested tokenizers without an independent executable. The design compared it with [cloc](https://github.com/AlDanial/cloc) and [tokei](https://github.com/XAMPPRocky/tokei). Their standalone counters are useful for cross-checks. ExpertBr needs repeatable filtering and content-level caching between Git, plain-directory and privacy-aware publication workflows. The [Pygments lexers](https://pygments.org/docs/lexers/) allow all three sources to share the same categorization while keeping file access inside ExpertBr.
