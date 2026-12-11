# piccola-accademia-static

Static, Markdown-first reconstruction of the public PIKIMONI marketing site for GitHub Pages.

## Scope

Included public pages: home, about, administrators, authors, the student-work gallery, pricing, and login and registration information. The authenticated learning application is intentionally not copied.

The uploaded export in `../legacy/pikimoni.ru/` is the reference for migration. It is ignored by Git and is only available for local comparisons. Review text, prices, links, privacy/legal content, and image rights before publishing.

## Run locally

```bash
bundle install
bundle exec jekyll serve --livereload
```

Open `http://127.0.0.1:4000`.

To validate a built site and compare its content with the local legacy export, run from the repository root:

```bash
cd pikimoni.ru
bundle exec jekyll build
cd ..
python scripts/validate_site.py pikimoni.ru/_site --legacy legacy/pikimoni.ru
```

CI checks generated pages and local links without the ignored legacy export. The legacy comparison also checks visible text, prices, links, and raster images; it does not establish image rights or verify external services.

The migration replaces legacy internal routes with the new routes, changes the presentation, and omits decorative Tilda SVG icons. It restores the export's wording rather than the earlier reconstruction's summaries; for example, the school-account price previously shown on the registration page was not present in the export and was removed. No prices or claims were updated from external sources.

## Dynamic functionality

The exported pages link to the existing PIKIMONI application for login and to МирГоворит for teacher and parent registration. School registration is handled by contacting the team; the exported pricing page describes prices but does not contain a payment form. The static site does not implement these services.

Replacing them would require a separate project to define the application and account requirements, implement secure server-side authentication and data storage, integrate registration and payment providers, and address privacy, operations, and migration of existing accounts. The export alone does not establish how those services work.

## Content and themes

The homepage is maintained in `_data/home.yml` and rendered by `_layouts/home.html`; its `getting_started` entries are displayed as separate paragraphs. The price table is maintained in `_data/prices.yml` and rendered by `_includes/price-table.html`; each entry has a program, an author, an image, and five prices in the order shown in the table. Team biographies are in `_data/administrators.yml` and `_data/authors.yml`, rendered by `_layouts/team.html`.

`theme_name` in `_config.yml` selects a class on the page body. For example, a future winter theme can use `.theme-winter` selectors in the stylesheets and override the existing CSS custom properties. No seasonal styles are included yet.

## Publish on GitHub Pages

1. Create a GitHub repository named `piccola-accademia-static`.
2. Push the repository to the `main` branch.
3. In **Settings > Pages**, choose **GitHub Actions** as source.
4. The included workflow builds and deploys the Jekyll site.

## Custom domain

After validating the GitHub Pages preview, configure the custom domain in repository Pages settings and update DNS. Add a `CNAME` file only when ready to switch production traffic.

## Images

The logo, homepage, team, pricing, and student-work images are in `assets/images/`. Confirm that you have permission to republish each image. Do not commit private application content, credentials, subscriber data, or copyrighted course materials.
