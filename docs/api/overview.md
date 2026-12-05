# API starting point

The API is versioned under `/api/v1`. The health endpoint is `GET /api/v1/health`. FastAPI publishes an interactive schema at `/docs` during local development.

## Authentication and candidate profile

Registration and login return a bearer access token. Send it as `Authorization: Bearer <token>` to protected endpoints. Access tokens expire after the configured `ACCESS_TOKEN_EXPIRE_MINUTES` (12 hours by default). Each authenticated account can access only its own profile. Passwords are stored as salted PBKDF2 hashes. Set a long random `AUTH_SECRET_KEY` in the environment before deployment.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/api/v1/auth/register` | Create an account and return an access token. Requires a valid email and a password of at least 10 characters. |
| POST | `/api/v1/auth/login` | Verify credentials and return an access token. |
| GET | `/api/v1/auth/me` | Return the signed-in account. |

## Candidate profile

The profile endpoints require authentication and scope reads and writes to the signed-in account. They accept candidate-provided profile facts.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/v1/profile` | Return the saved profile, or `404` if no profile has been saved. |
| PUT | `/api/v1/profile` | Create or replace the signed-in candidate's profile. Validation errors return `422` with field details. |
| POST | `/api/v1/profile/resume/parse` | Upload a PDF, DOCX, or TXT file (multipart field `file`, maximum 8 MB). Returns extracted text and suggested profile fields without saving them. |

The profile contains a required `full_name`; optional `email`, `experience`, `education`, and `resume_text`; and lists for `target_roles`, `preferred_locations`, `work_preferences`, and `skills`. A successful response includes `created_at` and `updated_at`. Resume parsing is local and heuristic; extracted values are suggestions and must be reviewed and saved explicitly by the candidate. Searchable PDF text is extracted directly. Pages with little or no embedded text are rendered and OCR'd locally with RapidOCR; up to 20 pages per PDF can require OCR. OCR runs on the CPU in a worker thread, so the first scanned upload can take longer while its engine loads. The OCR path returns `503` if backend OCR dependencies are unavailable and `422` if a scan cannot be read.

When upgrading a database that contains the old shared profile, the migration leaves that row unassigned so it cannot be exposed to whichever account registers first. Re-enter its details under the intended account after upgrading.

## Job search

`GET /api/v1/jobs` requires a bearer token. By default it combines listings from Arbeitnow and Remotive, with an option to select either source. Results contain the title, company, location, remote flag, tags, job types, a plain-text description excerpt, posted date, salary metadata when parsed, inferred experience level when recognizable, source listing URL, `match_score`, and `match_reasons`. Jobs are ordered by descending score when profile signals are available. Salary and experience metadata may be absent when a source does not provide recognizable information; experience level is inferred from listing text if no structured level is available.

Matching is deterministic and uses only saved candidate-provided data: target roles (30%), skills (45%), preferred locations (15%), and work preferences (10%). A dimension is included only when the candidate has saved values for it; the remaining weights are normalized to 100%. `match_reasons` reports matched and unmatched values and each signal's contribution. If no matching fields have been saved, `match_score` is `null` and listings retain source order. This is a transparent heuristic, not a hiring recommendation or a guarantee of job fit.

| Query parameter | Behavior |
| --- | --- |
| `q` | Case-insensitive terms matched against title, company, description, tags, and job type. All terms must match. |
| `location` | Case-insensitive substring of the job location. |
| `remote` | `true` returns remote listings; `false` returns those not marked remote. |
| `job_type` | Case-insensitive substring match against job types. |
| `company` | Case-insensitive substring of the company name. |
| `experience_level` | `internship`, `entry`, `mid`, `senior`, or `lead`; returns listings with a matching level in structured data or recognizable listing text. |
| `posted_within_days` | Return listings posted within the last 1–365 days. Listings without a known posting date are excluded. |
| `salary_min`, `salary_max` | Numeric range bounds in the listed salary's currency and period. At least one bound can be supplied; bounds must be positive and minimum cannot exceed maximum. |
| `salary_currency`, `salary_period` | Required with salary bounds. Currency is a three-letter code; period is `year`, `month`, `hour`, or `unspecified`. Only listings with a parsed matching currency and period are compared. |
| `source` | `all` (default), `arbeitnow`, or `remotive`. |
| `page` | Result page number, starting at 1. |

Salary range filtering compares amounts only when the listing includes a parseable range and currency. Listings without a stated pay period are grouped under `unspecified`; no currencies or pay periods are converted. Provider fields are not complete, so missing salary data is not treated as zero. Arbeitnow pages are cached in-process for five minutes. Remotive's feed is cached for six hours in accordance with its recommendation to request data no more than four times daily. Each listing links directly to its original source. Remotive listings may be delayed by 24 hours and are labeled with Remotive attribution as required by its [public API terms](https://remotive.com/remote-jobs/api). Arbeitnow listings remain available for Europe-focused searches.

## Saved jobs

Saved listings are stored as candidate-owned snapshots, so they remain available even if the live source removes or changes a listing. All endpoints require authentication and only return or change the signed-in candidate's saved jobs.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/v1/jobs/saved` | List saved listings, newest first. |
| POST | `/api/v1/jobs/saved` | Save a job listing snapshot. Saving the same listing again updates its snapshot without creating a duplicate. |
| DELETE | `/api/v1/jobs/saved?job_id=<listing-id>` | Remove a saved listing. Repeating the request is safe. |

Apply database migrations before using these endpoints; the saved-jobs table is added by revision `20261127_0003`.

## Application tracking

Application records are private to the signed-in candidate. Status values are `interested`, `applied`, `interviewing`, `offer`, `rejected`, and `withdrawn`. Follow-up dates are stored as calendar dates and surfaced in the Applications page as due, upcoming, or overdue reminders. The page also shows private analytics by status, response rate, and average time from application to interview. Response rate uses submitted applications (`applied`, `interviewing`, `offer`, or `rejected`) as its denominator, and treats `interviewing`, `offer`, or `rejected` as a response. Time to interview includes only records with both dates. Changing a status to `interviewing` records today's date automatically; candidates can edit the date for older applications.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/v1/applications` | List the signed-in candidate's applications, newest activity first. Accepts an optional `status` filter. |
| GET | `/api/v1/applications/analytics` | Return status counts, submitted/responded counts, response rate, and average days to interview for the signed-in candidate. |
| POST | `/api/v1/applications/{application_id}/interview-prep` | Generate role-specific practice questions from the owned application's job description and the candidate's saved profile. An optional `job_description` replaces and saves the application's description. Returns questions with rationale and profile connections; it does not generate answers. Requires a saved profile (`409`) and a job description (`422`). |
| POST | `/api/v1/applications` | Create an application record. `title` and `company` are required; listing URL, location, status, applied date, interview date, notes, and follow-up date are optional. |
| PATCH | `/api/v1/applications/{application_id}` | Update status, dates, notes, or listing details for an owned record. |
| DELETE | `/api/v1/applications/{application_id}` | Delete an owned application record. |

Migration revision `20261128_0004` creates the application table. Revision `20261202_0006` adds the interview date used by analytics. Apply migrations with `alembic -c backend/alembic.ini upgrade head` before using these endpoints.

## Application materials

Material drafts are private to the signed-in candidate. Generation uses a local template with saved profile facts and optional job description text; skills already present in both the profile and job description are prioritized. It does not call an LLM or invent missing candidate facts. Drafts remain editable and must be reviewed by the candidate before use. Editing reviewed content clears its review marker.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/v1/materials` | List the signed-in candidate's drafts. Accepts optional `application_id`. |
| POST | `/api/v1/materials/generate` | Generate and persist a `resume` or `cover_letter` draft for an owned `application_id`, or standalone using `job_title` and `company`. `job_description` can be supplied or comes from the application record. |
| PATCH | `/api/v1/materials/{draft_id}` | Save edited `content`, mark it reviewed with `reviewed: true`, or clear review with `reviewed: false`. |
| GET | `/api/v1/materials/{draft_id}/export?format=pdf` or `?format=docx` | Download the saved draft as PDF or DOCX. Only reviewed drafts can be exported (`409` otherwise). |
| DELETE | `/api/v1/materials/{draft_id}` | Delete an owned draft. |

Export downloads contain the saved draft version and are available only to its owner after review. Saving content edits clears the review marker, so the edited version must be reviewed again before exporting. PDF export uses ReportLab; DOCX export uses python-docx.

Application records accept optional `job_description` text so it can be reused when generating drafts. Migration revision `20261129_0005` adds this field and the draft table.

Interview preparation is deterministic and uses the saved candidate profile and supplied or stored job description. It turns listing requirements into practice prompts and highlights relevant profile skills or experience; candidates should answer using their own accurate examples. It does not call an LLM or invent answers.

Apply database migrations before starting the API:

```powershell
alembic -c backend/alembic.ini upgrade head
```

Employer submission integrations and additional job providers remain planned.
