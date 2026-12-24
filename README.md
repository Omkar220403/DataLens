# DataLens

**Upload. Explore. Understand.**

DataLens aims to make exploratory data analysis accessible without programming. The first milestone provides a responsive homepage, a live API connection check, and an automated backend test. Upload a CSV to validate it and see its row and column counts.

## Objectives

- Help people explore CSV structure and identify quality issues.
- Explain distributions and patterns through statistics and interactive charts.
- Support data cleaning and export as later milestones.

## Technology and structure

The two applications run independently so backend tests and frontend builds can run without the other server.

- Next.js App Router, React and TypeScript handle rendering and types. Tailwind CSS, shadcn/ui and Lucide React provide styling, components and icons. Recharts is installed for future charts.
- Uvicorn serves FastAPI. Pydantic supports validation. Pandas, NumPy and python-multipart are installed for later dataset processing and uploads. Pytest and httpx2 support FastAPI TestClient.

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

## CSV validation

Select Upload CSV on the homepage or send a multipart POST to /api/v1/datasets/upload with the field named file. The API accepts UTF-8 .csv files up to 10 MiB with unique, nonblank column names and at least one data record. Use commas as separators. Empty lines are skipped and each record must match the header width. The API accepts up to 2,000 columns to bound the size of the profile. It returns rows, columns and a profile array in header order, then discards the file.

## Column profiling

Each entry includes name, inferred type, missing count and unique count. Whitespace is trimmed. Blank cells and exact NA, N/A, NULL and NaN markers count as missing regardless of case or surrounding whitespace. Unique counts use exact nonblank strings, so 001 and 1 remain distinct. These markers also apply to categorical codes.

Inference checks all populated values for true/false, integers, decimal or scientific numbers, and calendar dates (YYYY-MM-DD or consistent day/month or month/day with slashes or hyphens and four-digit years). Mixed formats can fall back to Text. Entirely blank columns display Empty. Numeric identifiers and 0/1 flags appear as integers.

## Dataset preview

The upload response includes a `preview` array with the first 10 data records or all records for smaller files. Each row contains strings in profile order. The read-only table below the profile preserves leading zeros, decimal formatting and embedded line breaks. Missing cells return JSON null and appear as italic null. Row numbers count data records from 1. Validation and profiling cover the entire CSV.

## Descriptive statistics

The upload response includes a `statistics` array for Integer and Number columns in header order. Each entry contains name, count, mean, median, minimum, maximum, range (maximum minus minimum) and std_dev (sample standard deviation with divisor n - 1). A single observation gives a null standard deviation, displayed as a dash.

Calculations include repeated values across the whole file and skip missing cells. Numeric identifiers and flags are included. Calculations use double precision, so very large integers may lose precision. Columns with nonfinite numeric conversions or an overflowing range are omitted. Hover over a rounded result to see the returned value.

## Handle missing values

After uploading a CSV with missing cells, choose a method for each affected column. Keep missing is the default. Review changes resends the original CSV and shows the fill values and counts. Apply changes updates the profile, preview and statistics. Undo changes restores the original results. The browser holds the file until another upload or page reload. Edits last for this session and leave the source CSV intact.

Mean and median use all observed numeric values in the column. Most frequent counts trimmed strings and resolves ties by first occurrence. Custom values must match the column type. Entirely empty columns accept custom values only. DataLens treats columns containing only numeric zeros or ones as flags, even if just one of those values appears. Both the UI and API restrict flag fills to 0 or 1.

The multipart upload endpoint accepts an optional JSON string in the rules field. Omit columns to keep their missing cells. For example, use `{"Sales":{"method":"median"},"Holiday_Flag":{"method":"custom","value":"0"}}`. Available methods are mean, median, mode and custom. The response includes filled_with on changed columns.

## Chart recommendations and column roles

In Column profile, check the suggested role for each column. Suggestions use inferred types and column names, so verify identifiers such as Store before choosing an analysis. Role edits apply to the current upload. Ignore excludes a column from chart and fill choices. Descriptive statistics still cover numeric columns.

Under Chart recommendations, choose a goal and available columns. DataLens suggests a chart and explains how to use it. For example, select Change over time for total sales by date, Compare groups for average sales by store, or Distribution for a sales histogram. Recommendations use the profile already in the browser. Interactive charts appear directly below the controls.

Empty columns start as Ignore. Select Binary flag to allow only 0 or 1 as custom fills. The optional role in each upload rule accepts measure, identifier, category, flag, date or ignore. For example, use `{"Holiday_Flag":{"role":"flag","method":"custom","value":"0"}}`. Changing a role excludes incompatible draft rules from review. Undo applied changes before editing a filled column.

## Interactive charts

Choose an exploration goal and columns in Interactive charts. Hover over marks for values. For Change over time, select Day (default), Week, Month, Quarter or Year. Weekly labels show the Monday starting each week. Calendar quarters start in January, April, July and October. Sum and Average use all eligible rows per period. Periods without observations are skipped. For ambiguous dates like 03/04/2020, the parser prefers day first when both interpretations fit the column. Compare groups uses sums or averages. Group sizes counts rows. Distribution uses equal-width intervals with the maximum included in the last bin. Relationship plots paired numeric values.

Each chart selection resends the CSV and applied fill values to POST /api/v1/datasets/chart. Use multipart fields file and spec, with spec containing JSON such as `{"goal":"trend","x":"Date","y":"Weekly_Sales","total":true}`. The API processes the entire file and skips rows missing a selected value. Above 30 groups it displays the highest 10. Scatter plots sample up to 2,000 pairs and trends support up to 2,000 periods after grouping. Set the optional trend field `interval` to `day`, `week`, `month`, `quarter` or `year`.

## Duplicate review

Use Check for duplicates before applying missing-value fills. Entire row compares all parsed fields. Selected columns checks a combination such as Store and Date. Matching preserves case, whitespace, leading zeros and literal missing markers. A match keeps the first record in file order. Review the conflict count and sample differences before choosing removal. Row numbers start at 1 after the header and skip empty lines.

Removal updates the session preview, profile, statistics and charts. Fill calculations use retained rows. Undo fills before undoing removal. The CSV on disk stays intact.

POST /api/v1/datasets/duplicates accepts a multipart file and a JSON spec such as `{"columns":["Store","Date"]}`. An empty columns array compares entire rows. Apply that same object in the upload form field deduplicate or in the chart spec under deduplicate. Omitting deduplicate preserves every row.

## Roadmap

1. Project initialization
2. CSV upload and validation
3. Data profiling engine
4. Dataset preview
5. Descriptive statistics
6. Automatic chart recommendations
7. Interactive visualizations
8. Data cleaning (current)
9. Export functionality
10. Deployment
