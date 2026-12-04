# Development

The package lives in `src/expertbr`. The built-in web client and workflow templates are package resources. Example configurations live in `examples`.

```sh
python -m pip install -e ".[dev]"
python -m ruff check
python -m pytest -q
python -m build
```

To run the browser tests, install Chromium with `python -m playwright install chromium` and set `EXPERTBR_BROWSER=managed`. You can also set `EXPERTBR_BROWSER` to an installed Chromium executable. Set `EXPERTBR_SCREENSHOTS` to save the browser test captures.

The Pages workflow measures the committed source tree using `examples/pages.json` and exports the site. Enable GitHub Actions as the Pages source before dispatching the workflow. Set the repository variable `EXPERTBR_PAGES_ENABLED` to `true` to deploy on pushes to `main`.

Use fixture data for tests and keep private workspace files, scan state and generated bundles out of source control.
