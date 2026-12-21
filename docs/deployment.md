# Deployment

The site is static HTML, CSS, and JavaScript, so it deploys to GitHub Pages without a server or build step. To exercise the runtime fetches before deploying, serve it locally as described in [quick_start.md](./quick_start.md).

## Deploy script

```bash
./deploy.sh
```

`deploy.sh` prints the current branch, asks whether to regenerate the SEO blocks in `index.html`, prints the changed files, asks for confirmation, prompts for a commit message (default: "Update"), stages all changes, commits, pushes the checked-out branch to GitHub, and prints the site URL.

## SEO sync

The publication and tool lists in `index.html` appear twice: as JSON-LD `ItemList` blocks for search engines and as `<noscript>` lists for readers without JavaScript. Both copies are generated from [content/publications.md](../content/publications.md) and [content/opensource.md](../content/opensource.md) by [sync-seo.py](../sync-seo.py).

```bash
python3 sync-seo.py
```

`sync-seo.py` rewrites the regions between the `BEGIN GENERATED` and `END GENERATED` comments in `index.html`. The importance order, excluded venue labels, tool order, and tool descriptions live in [seo.json](../seo.json); titles, authors, venues, links, and years come from the content pages. `python3 sync-seo.py --check` exits non-zero when `index.html` is stale.

`deploy.sh` asks before running the script. Declining the prompt skips the sync and leaves `index.html` unchanged.

## Manual deployment

```bash
git add .
git commit -m "Update homepage content"
git push origin console
```

The deployed branch is `console`, which is also the default in the Pages settings below.

## GitHub Pages settings

In the repository, under Settings → Pages:

* Source: Deploy from a branch.
* Branch: `console`, folder `/ (root)`.
* Save. GitHub rebuilds the site within a minute or two.

The published site is https://connglli.github.io/.

## Troubleshooting

* 404 on a content page: the `content:` paths in [console.config.yaml](../console.config.yaml) resolve from the site root; check the path against the deployed file.
* The whole page reloads when a command runs: the input reached normal form submission instead of the hash route (`#/command`).
* Stale content after a deploy: hard refresh (Cmd+Shift+R or Ctrl+Shift+R); GitHub Pages can lag the push by a minute or two.
