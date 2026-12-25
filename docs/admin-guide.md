# Website and scheme administration

Current prototype behavior: [Automatic one-time ingestion](one-time-ingestion.md). New websites are ingested on addition/startup; periodic polling and revisits are disabled.


Use `/admin/` to log in with a staff account. The dashboard links directly to **Manage websites**, **Manage schemes**, crawl history and jobs. Normal citizen accounts have no admin access.

## First login on this Windows workspace

From the `aashraya` directory, with the local database running:

```powershell
$env:DJANGO_DEBUG='true'
$env:DEMO_MODE='true'
$env:DATABASE_URL='postgresql://aashraya:local_dev_password@127.0.0.1:55432/aashraya'
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py createsuperuser
```

Enter your own email, full name and password at the prompts. No shared/default administrator password is created. Restart the backend after installing this update, then open **http://127.0.0.1:8000/admin/**. The development frontend also proxies `/admin/` after restarting Vite. Docker uses **http://localhost:8080/admin/**; run `docker compose exec backend python backend/manage.py createsuperuser` to create an account in that database.

Superusers can use all controls. For limited staff accounts, set **Staff status** and grant the required view/add/change/delete permissions for **Source websites** and **Schemes**. Document selection and history inspection additionally need view permissions for document versions, documents, revisions and the relevant scraper records. User management should remain restricted to trusted administrators.

## Websites

The registry already existed: `core_sourcewebsite` stores website identity, `scraper_sourceconfig` stores its one-to-one crawling configuration, and `scraper_listing` stores one or more notice listing URLs. These existing tables are reused; there is no parallel registry.

1. Select **Add website**, enter only the website URL and click **Add Website**.
2. Watch discovery and verification progress on the resulting page. The app generates defaults, finds publication sections and detects selectors and attachment locations.
3. Passed sections activate automatically. If the report requests access clarification, confirm the actual policy/permission and record a note under Access clarification. If detection fails, retry or use Advanced settings for manual repair.

The backend now starts scraper services automatically through the normal PowerShell launcher/runserver; restart an already-running backend once after this update. Docker starts the separate scraper containers by default. For previously registered websites, use the **Retry automatic discovery and verification** action. See [Automatic setup](automatic-website-setup.md) for detection limits and optional global AI configuration.

Deleting a website removes it from the active website list, disables its crawler and listings, and prevents it being re-enabled through advanced settings. Jobs, originals, logs and source citations remain stored. This is a retained deletion, not a destructive purge. Existing published schemes citing that website remain available unless separately edited, archived or deleted.

## Schemes

1. Select **Add scheme**, or open an existing scheme to update it.
2. Enter English and Nepali text. Checklist fields accept one item per line. Select categories, occupations and target groups using the searchable selection controls.
3. Set benefits, issuing authority, ages and dates where established by the source. Normalized date fields use AD; original date wording retains the source's exact BS/AD representation.
4. Explicitly set geographic coverage before publication; no nationwide coverage is assumed. Select Nationwide, a province, district, local level or ward. The form resolves known ancestors from the selected district/local level and rejects conflicting selections. Ward numbers must exist in the reference data. To cover several areas, save one, then edit and choose **Add the selected area**. **Keep existing coverage** preserves all areas; **Replace coverage** replaces the new revision's areas.
5. Choose an existing document version, or clear that choice and enter a new specific source URL with its original text. The form does not fetch new source URLs. Enter exact evidence quotes, one per line, and explicitly confirm source review before publishing a real scheme.
6. Choose Draft, Published or Archived, then save. Draft and archived schemes are private. Publication requires both language titles, a category, geography and, for real schemes, reviewed source text with matching evidence. Demo records remain limited to demo mode and cannot be converted into real schemes.

Each save creates a new revision, copying the selected content, coverage and evidence. Prior revisions are read-only. Stable scheme IDs and bookmarks survive edits. The History section links to the saved revisions. A hidden revision identifier prevents an old edit form from overwriting a newer editor's work.

Deleting a scheme removes it from catalogue, recommendation, detail and saved-scheme API results and from active scheme management. It sets archived/deleted state while retaining revisions, source evidence and bookmark references. These references do not make the deleted scheme visible. There is no automatic permanent purge or restore UI.

## Update verification

The migration adding nullable deletion timestamps was applied to the existing local PostgreSQL database. Django configuration/migration checks are used for this update. No automated tests are run, following the user's instruction. No new administrator credentials, published schemes or enabled crawling sources are created by installation.
