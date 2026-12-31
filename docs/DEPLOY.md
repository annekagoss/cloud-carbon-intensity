# Deploying to GitHub Pages

`.github/workflows/deploy.yml` publishes `site/` and `data/latest.json` at
`https://annekagoss.github.io/cloud-carbon-intensity/`. It only runs when
someone starts it, and only from `main`. **A run makes the page public.**

## Before the first deployment

1. **Real data.** The workflow publishes the `data/latest.json` committed on
   `main`. It stops at "Assemble" and publishes nothing if the file is missing,
   unusable by the page, or sample data (`is_sample: true`).
2. **Pages setting (once).** In the repository, open
   [Settings → Pages](https://github.com/annekagoss/cloud-carbon-intensity/settings/pages)
   and under "Build and deployment", set **Source** to **GitHub Actions**.

## Deploy

Open [Actions → Deploy to GitHub Pages](https://github.com/annekagoss/cloud-carbon-intensity/actions/workflows/deploy.yml),
choose **Run workflow** and keep the branch on `main`. The run's `deploy` job
links to the live page.

## Automatic deployment (proposed, off)

The data is annual and `data/latest.json` is committed after review, so a
timed schedule would only republish the same file. Instead, the workflow has a
commented-out `push` trigger that deploys when `data/latest.json` or `site/`
changes on `main`. Uncomment it once the page is meant to be public.

New yearly figures still need someone to update and commit the data. A check
once or twice a year is enough.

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
