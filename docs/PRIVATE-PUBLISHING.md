# Private projects and profile publishing

## Choose what to publish

Add a project by URL, repository name, or local directory. Name it explicitly and use a public alias if needed. The five publication modes are:

| Mode | Export |
|---|---|
| Hidden | No contribution |
| Only in total | Measured lines contribute to aggregate size |
| Name and size | Chosen name, line count and size |
| Alias | Chosen alias, line count and size |
| Full | Chosen name, line count and size, plus a link when public access is independently verified |

Optional switches allow file counts, language/category breakdowns, patch counts, project dates/history, and appearance. To show ecosystem history, permit history for each included project and enable the ecosystem switch. Aggregate size can reveal an unnamed contribution by subtraction. Earlier exports can survive in Git history, caches, downloaded cards or forks.

For private GitHub projects, export a fine-grained token as `EXPERTBR_READ_TOKEN` in the local process environment. Give the token Contents read access only to the selected source repositories. Use a separate Contents write token for the public target only. The browser site never requests tokens and its sample uses unauthenticated GitHub endpoints.

Review the **Publication preview** in Studio or run `expertbr publish` to see the JSON. Use `expertbr publish --approve --site` once you're satisfied. Keep the private config and SQLite files outside public publication folders.

## ExpertXDA profile

1. Prepare `ExpertXDA/ExpertXDA` and add these markers to its profile README.

   ```md
   <!-- expertbr:start -->
   <!-- expertbr:end -->
   ```

2. Set up a separate private configuration repository. Copy [expertbr.yml](../src/expertbr/templates/expertbr.yml) to `.github/workflows/expertbr.yml` and commit `expertbr.private.json` with the selected projects. The Studio includes ExpertBridge, ExpertMagic, ExpertPvP, ExpertIDLE and ExpertChat in its source suggestions. Add whichever projects you want to measure.
3. Configure Actions secrets `EXPERTBR_READ_TOKEN` if needed and `EXPERTBR_WRITE_TOKEN` for `ExpertXDA/ExpertXDA`. Set variables `EXPERTBR_PUBLISH_REPO=ExpertXDA/ExpertXDA`, `EXPERTBR_PUBLISH_BRANCH` to the real profile branch, and `EXPERTBR_INSTALL` to a trusted wheel or revision. You can commit the supplied wheel under `tool/` inside the private workflow repo and point the variable at its relative path.
4. Run **Update ExpertBr** manually once. Make sure the branch allows the private workflow to commit its history file and the write token to update the target README and `expertbr/`. The GitHub trigger `expertbr-source-changed` also accepts repository dispatch events from your own source workflows. Scheduled execution follows GitHub's schedule availability and can start late.
5. To link to a personal site, serve the public directory with GitHub Pages and set `EXPERTBR_PAGE_URL` to its HTTPS URL. The workflow adds this link around the README card. For a profile that already uses a Pages site from the default branch, the dashboard is under the site's `expertbr/` directory.

GitHub Actions refreshes GitHub sources while your computer is off. For automatic local updates, register a runner with the `expertbr-local` label in your private automation repository and install Python and Git on that machine. Copy [expertbr-local.yml](../src/expertbr/templates/expertbr-local.yml) into the same private repository's workflow directory. Use paths the runner can read, such as absolute local paths. The local workflow writes a measurements file to the private repository. The hosted workflow imports it on its next run and continues using its previous copy while the computer is offline. The last measurement time can be published by enabling the freshness field.

### Transfer local measurements without replacing cloud history

On the local computer, run `expertbr history --transfer-out local-measurements.json --project PROJECT_ID`. Move the resulting file to the private automation checkout. Run `expertbr history --transfer-in local-measurements.json` there and commit the updated `.expertbr/history.sqlite3`. Re-importing the same file is idempotent. Local project locations in the two private configs must match as written. Relative paths are convenient when the private config lives beside the local checkout layout.

For manual publishing, use `expertbr publish --approve --readme PATH --asset-path expertbr --output PATH_TO_PROFILE/expertbr --site`. The update requires one pair of markers and preserves the surrounding README bytes.
