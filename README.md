# DataLens

**Upload. Explore. Understand.**

DataLens is a local CSV analytics app. Upload once, browse the linked dashboard, profile the data, review changes and export the results.

## Objectives

- Help people explore CSV structure and identify quality issues.
- Explain distributions and patterns through statistics and interactive charts.
- Review, apply and undo cleaning operations, then export the working data.

## Technology and structure

The two applications run independently so backend tests and frontend builds can run without the other server.

- Next.js App Router, React and TypeScript handle rendering and types. Tailwind CSS, shadcn/ui and Lucide React provide styling, components and icons. Recharts renders the interactive charts.
- FastAPI handles requests. DuckDB converts CSVs to text-preserving Parquet and computes profiles, statistics and aggregations in the backend. Pytest and FastAPI TestClient cover both session and compatibility APIs.

```text
DataLens/
|-- backend/
|   |-- app/
|   |   |-- main.py             FastAPI setup, CORS and route registration
|   |   |-- routers/health.py   HTTP health check
|   |   |-- core/               Shared configuration
|   |   |-- schemas/            Future request and response models
|   |   `-- services/           Future analysis logic
|   |-- tests/test_health.py
|   |-- .env.example
|   `-- requirements.txt
|-- frontend/
|   |-- public/
|   |-- src/
|   |   |-- app/                Homepage, layout and styles
|   |   |-- components/         API status and ui/ components
|   |   |-- lib/                Shared utilities
|   |   `-- types/              Shared TypeScript types
|   |-- .env.example
|   |-- components.json
|   |-- package.json
|   |-- package-lock.json
|   `-- tsconfig.json
|-- .gitignore
`-- README.md
```

## Local setup on Windows

Use PowerShell with Git, Node.js 24 LTS, npm and uv. The commands use Python 3.13, which uv can download automatically. Start each terminal in the repository root.

### Terminal 1 - backend

```powershell
Set-Location backend
uv venv .venv --python 3.13
uv pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

No backend environment variables are required. The explicit Python path runs the virtual environment directly without changing PowerShell execution policies.

- [Health check](http://localhost:8000/api/v1/health) returns the service name, version and health status.
- [Swagger UI](http://localhost:8000/docs) lets you try the endpoint.
- [OpenAPI schema](http://localhost:8000/openapi.json) describes the API.

### Terminal 2 - frontend

```powershell
Set-Location frontend
npm.cmd ci
Copy-Item .env.example .env.local
npm.cmd run dev
```

Open [DataLens](http://localhost:3000). Use this exact origin because the API allows browser requests from localhost on port 3000. The status component checks health on page load and gives up after five seconds. Refresh after restarting the API.

The local file sets `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`. This value is visible in the browser. Keep secrets out of public variables. Restart the dev server after changes and rebuild for production.

On subsequent starts, run only the directory change and the final command in each terminal. Use Ctrl+C to stop each server.

## Verification

From the repository root, run the endpoint and CORS test, lint, type checks and production build.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

## Upload once and query locally

Install the pinned DuckDB dependency with the backend requirements and restart FastAPI. Run a single API worker. Select **Upload CSV** for a comma-separated UTF-8 file up to **100 MiB** (104,857,600 bytes). Use a unique nonblank header, at least one record, at most 2,000 columns and records up to 2 MiB. All fields enter Parquet as strings to retain leading zeros and decimal spelling. The CSV reader can interpret quoted values and newlines. The temporary input is removed after conversion.

The first 10 records appear after conversion. Full-column profiling follows in a second request. Use Previous and Next to browse the rest. The browser holds an opaque dataset ID in component state and sends only settings and this ID for subsequent work. Edits are query settings and can be undone. Dashboard and chart components abort superseded requests. The server monitors disconnects, interrupts active DuckDB work and checks for cancellation between batches. Select Cancel to stop an upload or profiling request. If a DuckDB query takes too long, choose a shorter time range or a less detailed grouping.

**Storage and privacy.** Keep this development API on localhost. A random ID grants access to its dataset. Treat it like a password. Temporary Parquet data, scratch files and pending downloads use the operating system temporary directory. Choose **Remove dataset** to release a session. Replacement uploads remove the previous dataset. Idle sessions expire after an hour with a one-minute sweep, and busy requests hold their dataset until work finishes. A server restart invalidates IDs. A browser refresh loses the reference. An abnormal process exit may leave temporary files. Use one local API process. Multiple workers or public deployment require a shared dataset registry and authenticated access.

**Resource limits.** Two heavy jobs run at once in worker threads. Each connection uses two DuckDB threads, a 256 MB DuckDB memory budget and up to 2 GB of scratch disk. Total process memory can exceed that budget. Leave room for the CSV, Parquet, spill files and downloads. Wide files, columns with many distinct long strings and concurrent operations may require more memory or time. The browser allows five minutes for import and initial profiling and three minutes for chart requests.

### Session API

Start with POST /api/v1/datasets/import with the raw CSV as the request body and Content-Type text/csv. The 201 response contains dataset_id, header, rows and preview. For subsequent POST requests under /api/v1/datasets/query/, use a form field dataset_id and the following settings.

| Action | Settings | Result |
| --- | --- | --- |
| upload | Optional rules and deduplicate as JSON form fields | Profile, statistics and first page |
| page | JSON spec with offset, limit (1 to 100) and optional deduplicate | Original cells from the retained rows. The preview overlays applied fills locally. |
| dashboard, chart | JSON spec with column names, filters, fills and deduplicate | Aggregations or limited points |
| duplicates | JSON spec with columns | Counts and examples |
| export | JSON spec with fills, deduplicate and protect | CSV attachment |

DELETE /api/v1/datasets/session/{token} removes a dataset. An expired or unknown ID returns HTTP 410. Legacy multipart endpoints remain available for clients using files up to 10 MiB. The web application uses the session API.

### Reproduce the large file benchmark

Run in the backend directory with the dependencies installed.

```powershell
.\.venv\Scripts\python.exe benchmark_large.py
```

This generates a 100 MiB synthetic CSV with repeated sales records, uses a loopback HTTP server for streaming import and download, and checks profiling, pagination, filtering, charts, duplicate review, fills, undo and removal. The other requests use the in-process test client. It prints operation times and process peak working set. The CSV is synthetic and results vary by machine and data distribution.

## Column profiling

Each entry includes name, inferred type, missing count and unique count. Whitespace is trimmed. Blank cells and exact NA, N/A, NULL and NaN markers count as missing regardless of case or surrounding whitespace. Unique counts use exact nonblank strings, so 001 and 1 remain distinct. These markers also apply to categorical codes.

Inference checks all populated values for true/false, integers, decimal or scientific numbers, and calendar dates (YYYY-MM-DD or consistent day/month or month/day with slashes or hyphens and four-digit years). Mixed formats can fall back to Text. Entirely blank columns display Empty. Numeric identifiers and 0/1 flags appear as integers.

## Dataset preview

The profile response includes a `preview` array with the first 10 data records or all records for smaller files. Each row contains strings in profile order. The read-only table below the profile preserves leading zeros, decimal formatting and embedded line breaks. Missing cells return JSON null and appear as italic null. Row numbers count data records from 1. Validation and profiling cover the entire CSV.

## Descriptive statistics

The profile response includes a `statistics` array for Integer and Number columns in header order. Each entry contains name, count, mean, median, minimum, maximum, range (maximum minus minimum) and std_dev (sample standard deviation with divisor n - 1). A single observation gives a null standard deviation, displayed as a dash.

Calculations include repeated values across the whole file and skip missing cells. Numeric identifiers and flags are included. Calculations use double precision, so very large integers may lose precision. Columns with nonfinite numeric conversions or an overflowing range are omitted. Hover over a rounded result to see the returned value.

## Handle missing values

After uploading a CSV with missing cells, choose a method for each affected column. Keep missing is the default. Review changes sends the dataset ID and fill rules and shows the fill values and counts. Apply changes updates the profile, preview and statistics. Undo changes restores the original results. The browser keeps the ID in the current tab. Edits last for this session and leave the source CSV intact.

Mean and median use all observed numeric values in the column. Most frequent counts trimmed strings and resolves ties by first occurrence. Custom values must match the column type. Entirely empty columns accept custom values only. DataLens treats columns containing only numeric zeros or ones as flags, even if just one of those values appears. Both the UI and API restrict flag fills to 0 or 1.

The multipart upload endpoint accepts an optional JSON string in the rules field. Omit columns to keep their missing cells. For example, use `{"Sales":{"method":"median"},"Holiday_Flag":{"method":"custom","value":"0"}}`. Available methods are mean, median, mode and custom. The response includes filled_with on changed columns.

## Chart recommendations and column roles

In Column profile, check the suggested role for each column. Suggestions use inferred types and column names, so verify identifiers such as Store before choosing an analysis. Role edits apply to the current upload. Ignore excludes a column from chart and fill choices. Descriptive statistics still cover numeric columns.

Under Chart recommendations, choose a goal and available columns. DataLens suggests a chart and explains how to use it. For example, select Change over time for total sales by date, Compare groups for average sales by store, or Distribution for a sales histogram. Recommendations use the profile already in the browser. Interactive charts appear directly below the controls.

Empty columns start as Ignore. Select Binary flag to allow only 0 or 1 as custom fills. The optional role in each upload rule accepts measure, identifier, category, flag, date or ignore. For example, use `{"Holiday_Flag":{"role":"flag","method":"custom","value":"0"}}`. Changing a role excludes incompatible draft rules from review. Undo applied changes before editing a filled column.

## Interactive charts

Choose an exploration goal and columns in Interactive charts. Hover over marks for values. For Change over time, select Day (default), Week, Month, Quarter or Year. Weekly labels show the Monday starting each week. Calendar quarters start in January, April, July and October. Sum and Average use all eligible rows per period. Periods without observations are skipped. For ambiguous dates like 03/04/2020, the parser prefers day first when both interpretations fit the column. Compare groups uses sums or averages. Group sizes counts rows. Distribution uses equal-width intervals with the maximum included in the last bin. Relationship plots paired numeric values.

Each chart selection sends the dataset ID and applied fills to POST /api/v1/datasets/query/chart. Use form fields dataset_id and spec, with spec containing JSON such as `{"goal":"trend","x":"Date","y":"Weekly_Sales","total":true}`. The API processes the entire file and skips rows missing a selected value. Above 30 groups it displays the highest 10. Scatter plots sample up to 2,000 pairs and trends support up to 2,000 periods after grouping. Set the optional trend field `interval` to `day`, `week`, `month`, `quarter` or `year`.

## Duplicate review

Use Check for duplicates before applying missing-value fills. Entire row compares all parsed fields. Selected columns checks a combination such as Store and Date. Matching preserves case, whitespace, leading zeros and literal missing markers. A match keeps the first record in file order. Review the conflict count and sample differences before choosing removal. Row numbers start at 1 after the header and skip empty lines.

Removal updates the session preview, profile, statistics and charts. Fill calculations use retained rows. Undo fills before undoing removal. The CSV on disk stays intact.

POST /api/v1/datasets/query/duplicates accepts a dataset_id and a JSON spec such as `{"columns":["Store","Date"]}`. An empty columns array compares entire rows. Apply that same object in the upload form field deduplicate or in the chart spec under deduplicate. Omitting deduplicate preserves every row.

## Export functionality

- **Download CSV** under Export dataset downloads all current rows and columns as UTF-8 CSV. The browser posts the ID and cleaning settings to /api/v1/datasets/query/export. The API writes batches to a temporary file and serves the attachment using FileResponse. The service keeps the first matching record before replacing missing cells. Undo updates subsequent downloads. Unfilled missing markers retain their source spelling. The session export limit is 512 MiB.
- Spreadsheet protection defaults to on. It adds an apostrophe before formula-like text including headers beginning with =, +, - or @ after whitespace. Signed numeric values keep their sign. Clear this option for raw values when importing into another analysis tool. Open untrusted CSVs with formula evaluation disabled.
- **Download statistics CSV** saves the numeric summary table at full returned precision. Undefined standard deviations appear as empty cells. Formula-like column names receive an apostrophe.
- **Download PNG** saves the visible chart at twice the display resolution with the title, axis labels, row counts and sampling or group limits. Both statistics and PNG downloads run in the browser.

## Interactive dashboard

Upload a CSV to see a dashboard above Column profile. DataLens chooses fields from their suggested roles, prioritizing sales or revenue, store and holiday columns. Customize dashboard changes the grouping, flag, date and aggregation. Use Row count for categorical data. Select a bar to filter the whole dashboard, select it again to clear it, or use Reset filters. Changing column roles rebuilds the dashboard with new defaults.

Each selection sends the dataset ID and dashboard settings to POST /api/v1/datasets/query/dashboard. Applied duplicate removal and fills affect the results. Filters are local to the dashboard. Previews, standalone charts, descriptive statistics and exports cover the full working dataset. Dashboard settings last until the page reloads or a new upload replaces the file.

Date bounds are inclusive. Missing measurements are excluded from totals and averages. Averages weight each populated row equally. Each chart skips records missing its grouping field. Trends show up to 2,000 populated periods. Bars show up to ten groups ranked by the chosen metric. Filter lists show up to 500 distinct values.

## Roadmap

1. Project initialization
2. CSV upload and validation
3. Data profiling engine
4. Dataset preview
5. Descriptive statistics
6. Automatic chart recommendations
7. Interactive visualizations
8. Data cleaning
9. Export functionality
10. Interactive dashboard
11. Large CSV support (current)
12. Deployment

## Free private demo on Render

The repository includes a Render Blueprint with one Free Docker web service. Next.js exports static files during the image build. FastAPI serves them and the API from the same origin. Only the Python worker runs at request time.

1. Push the deployment files and app changes to your GitHub branch. Sign in to Render and choose New > Blueprint. Connect the DataLens repository and select that branch with render.yaml at the root.
2. Set DATALENS_PASSWORD to a long, unique, random ASCII password in the Blueprint prompt. Keep it in Render secrets. Confirm the plan says Free, with one instance and no paid extras. Leave payment information unset for a zero-spend demo.
3. Apply the Blueprint. Open the HTTPS onrender.com URL shown for the web service and sign in as datalens with that password. The health check at /api/v1/health stays available for Render.
4. Test a small sample, change a filter, export and remove the dataset. Review deploy logs if the health check fails. Use Manual Deploy for updates.

Use synthetic or public samples only. Anyone who knows the shared password can access the app. Each dataset ID still acts as an access key. Keep the server single-process. Do not share the login in the repository or screenshots.

The free demo limits uploads to 10 MiB, runs one heavy query at a time, and gives DuckDB one thread and a 128 MB memory setting. Actual memory use depends on the file. It expires sessions after 15 idle minutes. Render can spin down after 15 idle minutes. Restarts and redeployments clear all sessions. Use the regular local setup above for files up to 100 MiB.

### Hosted demo safeguards

Use one worker, a strong unique DATALENS_PASSWORD and HTTPS on Render. The hosted entry point registers only the dataset session API, static site and health check. Authentication covers all resources except the health check. Browser requests that change state must come from the same origin. Interactive API docs and legacy multipart uploads are disabled in this entry point. Local development uses app.main and keeps the local 100 MiB workflow.

- Five failed credential submissions per client address in a rolling minute block further sign-ins from that address until the oldest failure expires. The shared limit is 30 failures per minute. The initial browser password prompt does not consume a failed attempt.
- Uploads allow three attempts per address and ten overall per minute. Other write requests allow 90 per address and 180 overall per minute. Four operations can be in flight at once, including at most one import and one export. Rate limits return HTTP 429 with Retry-After. Only the Render ingress should set the final forwarded address. Global limits apply even when client addresses vary.
- The shared store accepts up to eight active datasets and 64 MiB of retained Parquet files. If capacity is exhausted, HTTP 507 tells the user to remove a dataset or wait for expiry. Source uploads, temporary conversion files, DuckDB scratch space (128 MB per query) and downloads (64 MiB per export) use additional disk. The storage quota applies to retained datasets.
- These limits live in memory and reset on restart. A shared password is appropriate only for a trusted demo with sample data. Keep dataset IDs private. Individual logins and per-user dataset ownership are required before accepting private data from multiple users.

To test the image locally from the repository root with Docker installed, set DATALENS_PASSWORD in the terminal environment and run the following commands.

~~~powershell
docker build -t datalens-demo .
docker run --rm -p 127.0.0.1:10000:10000 -e DATALENS_PASSWORD datalens-demo
~~~

Visit http://127.0.0.1:10000 for this local check. Use HTTPS on the hosted URL. See [Render free service limits](https://render.com/docs/free) and [Blueprint reference](https://render.com/docs/blueprint-spec).
