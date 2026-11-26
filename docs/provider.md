# Job provider contract

JSearch can be accessed through RapidAPI or directly through OpenWeb Ninja. Keys from these portals are not interchangeable.

For an **OpenWeb Ninja** key, configure:

```dotenv
JOB_PROVIDER=openwebninja
JOB_API_URL=https://api.openwebninja.com/jsearch/search-v2
JOB_API_KEY=your_openwebninja_key
```

The direct adapter sends `x-api-key`. `/search-v2` returns `data.jobs` and an opaque `data.cursor`; the frontend returns that cursor unchanged for the next page. The adapter supports current `apply_options` and legacy `job_apply_options`, keeping all valid links. First-page requests omit the cursor. Remote filtering uses `work_from_home=true` on v2. Numeric `page` requests remain supported for legacy `/search` and generic providers.

For a **RapidAPI** key, use `JOB_PROVIDER=jsearch`, `JOB_API_HOST=jsearch.p.rapidapi.com`, and a RapidAPI endpoint. A subscription to JSearch must be active in the RapidAPI account. A 401/403 now returns a specific configuration/access message instead of the generic provider error.

Official direct API documentation: https://www.openwebninja.com/api/jsearch . The configured direct route uses the same JSearch job fields as RapidAPI.

Legacy default adapter: JSearch through RapidAPI. Set JOB_PROVIDER=jsearch, JOB_API_KEY and optionally JOB_API_URL/JOB_API_HOST. API subscriptions and quotas belong to the user. No API credentials are included. Search uses role (or profile category/skills), location, page, remote_jobs_only, and employment_types. Pages are ranked independently; no claim of a global search ranking is made. JSearch does not supply a guaranteed total page count; continue until an empty page (the last button can lead to an empty page).

For your future API use JOB_PROVIDER=generic. Configure a trusted HTTPS JOB_API_URL. Requests use Bearer authentication and query/page/num_pages query parameters. Response:

```json
{"jobs":[{"id":"provider-id","title":"Role","company":"Company","company_website":"https://company.example","location":"City","description":"Full text","employment_type":"FULLTIME","work_mode":"remote","salary":{"min":null,"max":null,"currency":"INR","period":"YEAR"},"posted_at":null,"application_options":[{"publisher":"Employer","apply_link":"https://company.example/apply","is_direct":true}]}],"next_page":null}
```

All optional unavailable fields should be null. Multiple rows with the same ID merge application links; different publishers do not create extra jobs. Unsafe application URL schemes are discarded. Adapt normalize() and search() in backend/jobmatch/providers.py when your provider's final schema arrives. The generic provider must honor requested role/location/employment filters; work-mode and comparable salary filters are also checked locally. Jobs with unknown work mode or incomparable/missing salary remain visible with warnings. Currency is never converted. Salary period must match before filtering. Requirements are dictionary mentions from descriptions, not guaranteed mandatory requirements; review the original description.

Timeouts use 5s connect / 25s read and two bounded retries for transient 502/503/504. Rate limits return 429 and Retry-After to the caller, without sleeping or inventing cached jobs. Credentials and upstream response bodies never appear in client error messages.

## Saving provider jobs

Provider job IDs are opaque and can exceed 255 characters. The saved-jobs API preserves the complete provider ID, job description and all application options in the JSON payload. For long IDs it uses a SHA-256 storage key in the existing indexed database column, without truncating IDs or requiring a schema migration. Short IDs retain existing keys so older saved records still work. The frontend removes saved jobs using `DELETE /api/saved` with JSON `{ "id": "full-provider-id" }`, avoiding URL-length and encoding problems. Saves are idempotent within the active browser session.
