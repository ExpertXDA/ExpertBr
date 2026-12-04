# ExpertSI/1

The Bridge uses the historical estimate for **ExpertBridge 3.0.0** as a fixed numerical reference. Future releases do not change the unit. Divide the number of measured lines by 90,000 to obtain Br.

| Unit | Symbol | Exact lines per unit |
|---|---:|---:|
| Microbridge | μBr | 0.09 |
| Millibridge | mBr | 90 |
| Bridge | Br | 90,000 |
| Kilobridge | kBr | 90,000,000 |
| Megabridge | MBr | 90,000,000,000 |

Automatic formatting chooses the largest unit with an absolute value of at least one, or μBr for a smaller nonzero value. Display rounding uses half-up and can promote to the next unit. Zero defaults to Br. A manual unit remains fixed. Python conversion uses decimal arithmetic and accepts `uBr` as a CLI spelling.

## Physical and source

Physical counts recognized text in accepted files across production source, tests, documentation, configuration and build scripts. A line ends at LF, CRLF or bare CR. A final unterminated line counts. A terminal newline does not create an additional blank line. Empty files have zero lines. Empty and whitespace-only lines are blank. Lines with both code and comments count as code. Python docstrings are string literals and count as code. Comment classification uses Pygments tokens. Languages report code, comment and blank lines for source and test files. The line-category totals use physical lines.

Source counts only nonblank, noncomment lines in files categorized as production source. Test directory and filename conventions, known docs formats, config formats, and common build filenames are categorized separately. Category and language totals answer different questions.

Files use UTF-8 by default. BOM-tagged UTF-16 and UTF-32 are supported. After UTF-8, the scanner tries Windows-1252 and Latin-1. Legacy encodings are interpreted for line boundaries and mostly ASCII syntax. Files with raw control bytes indicative of binary content are rejected. Supported extensions and exact filenames are in [the registry](../src/expertbr/core.py). A file-size limit of 32 MiB bounds lexer memory and is reported in the skip count. There is no 32 MiB limit on the combined project. Directory counts include ancestors of measured files beneath the chosen scope. Empty directories, symlink entries and Git submodules are excluded.

## Selection policy

Git defaults to regular, tracked blobs at the selected version. Working-tree mode respects Git excludes where a Git root exists, or nested `.gitignore` rules on plain folders. Default filters remove common generated, minified, build, vendor, IDE and dependency paths. A limited generated-file header check inspects the first 2 KiB. POSIX-style include globs override built-in heuristics, including unknown extensions, and explicit exclude globs win. Git internals and ExpertBr private state stay excluded.

## Patches and comparisons

Ordinary unified diff hunks are evaluated for added, removed and context lines. Patch file physical size also counts headers and metadata. The patch counters remain independent of both Br methods. Combined merge hunks and binary payloads have no added, removed or context counts. A patch-driven repository's measurement covers its available tracked project text and separate patch counters. A parsed patch is not a measurement of the expanded upstream tree.

Compare results using the same ExpertSI version and method. The private ecosystem chart marks method, membership and source selection changes and suppresses growth across those boundaries. Public history is a projection for the currently authorized set of projects. It excludes historical measurements from other source selections and appears only with explicit permissions. Missing measurements produce no invented points.
