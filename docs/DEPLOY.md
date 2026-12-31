# Deploying to GitHub Pages

`.github/workflows/deploy.yml` publishes `site/` and `data/latest.json` at
`https://annekagoss.github.io/cloud-carbon-intensity/`. It only runs when
someone starts it, and only from `main`. **A run makes the page public.**

## Before the first deployment

1. **Real data.** The workflow needs a real `data/latest.json` in the format
   of [LATEST_JSON.md](LATEST_JSON.md), and the script that makes it isn't on
   `main` yet. Until it is, the workflow stops at "Assemble" and publishes
   nothing. It also refuses files with `is_sample: true`.
2. **Pages setting (once).** In the repository, open
   [Settings → Pages](https://github.com/annekagoss/cloud-carbon-intensity/settings/pages)
   and under "Build and deployment", set **Source** to **GitHub Actions**.

## Deploy

Open [Actions → Deploy to GitHub Pages](https://github.com/annekagoss/cloud-carbon-intensity/actions/workflows/deploy.yml),
choose **Run workflow** and keep the branch on `main`. The run's `deploy` job
links to the live page.

## Scheduled refresh (proposed, off)

The data is annual, so a monthly run is enough to pick up new yearly figures
and corrections. To turn it on, uncomment `schedule` in the workflow. It's
only useful if the workflow regenerates the data on each run. Two things to
know first:

- `stale_after_minutes` in `latest.json` must be longer than the time between
  refreshes. The default is 180 minutes, which would make the page show a
  "data is out of date" warning almost all the time.
- GitHub turns off scheduled workflows in public repositories after 60 days
  without repository activity.

## Check a build locally

```sh
npm run build                 # writes _site/, needs a real data/latest.json
npm run build -- --data data/sample/latest.json --allow-sample   # sample data
```

To see it under the same path as on GitHub Pages:

```sh
mkdir -p /tmp/pages && cp -R _site /tmp/pages/cloud-carbon-intensity
python3 -m http.server 8080 --directory /tmp/pages
# http://127.0.0.1:8080/cloud-carbon-intensity/
```

The browser tests check the same thing on every pull request.
