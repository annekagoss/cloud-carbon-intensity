# Deploying to GitHub Pages

`.github/workflows/deploy.yml` fetches live grid data and publishes the page at
`https://annekagoss.github.io/cloud-carbon-intensity/`. It only runs from
`main`. **A run makes the page public.**

## Before the first deployment

In the repository, open
[Settings → Pages](https://github.com/annekagoss/cloud-carbon-intensity/settings/pages)
and under "Build and deployment", set **Source** to **GitHub Actions**.

## Deploy once

Open [Actions → Deploy to GitHub Pages](https://github.com/annekagoss/cloud-carbon-intensity/actions/workflows/deploy.yml),
choose **Run workflow** and keep the branch on `main`. The run's `deploy` job
links to the live page.

## Refresh every hour

A page that isn't refreshed says "Out of date" after three hours. To refresh it
hourly, open
[Settings → Secrets and variables → Actions → Variables](https://github.com/annekagoss/cloud-carbon-intensity/settings/variables/actions)
and add a repository variable `HOURLY_REFRESH` with the value `true`. Delete it
to stop.

- It needs no API keys, and Actions minutes are free for public repositories.
- GitHub often starts scheduled runs late, and turns them off after 60 days
  without a commit to the repository.
- Each run saves the last readings in the Actions cache for the next one. If the
  cache is lost, "cleaner than usual" badges come back after a few days.
- If no live source answers, the committed annual averages are published. The
  build stops, and publishes nothing, if the data is unusable or is sample data.

## Check a build locally

```sh
npm run build                 # writes _site/ with the annual averages
python3 scripts/build_live.py && npm run build -- --data data/live/latest.json   # live
npm run build -- --data data/sample/latest.json --allow-sample   # sample data
```

To see it under the same path as on GitHub Pages:

```sh
mkdir -p /tmp/pages && cp -R _site /tmp/pages/cloud-carbon-intensity
python3 -m http.server 8080 --directory /tmp/pages
# http://127.0.0.1:8080/cloud-carbon-intensity/
```

The browser tests check the same thing on every pull request.
