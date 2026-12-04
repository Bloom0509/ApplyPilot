import { useEffect, useMemo, useState } from "react";
import { getJobs, getSavedJobs, removeSavedJob, saveJob } from "../services/api.js";

function JobCard({ job, isSaved, isSaving, onToggleSave }) {
  const posted = job.posted_at ? new Date(job.posted_at).toLocaleDateString() : null;
  const labels = [...job.job_types, ...job.tags].slice(0, 5);

  return (
    <article className="discovery-job-card">
      <div className="discovery-job-topline">
        <span className="job-source-label">{job.source} listing</span>
        {posted && <time dateTime={job.posted_at}>Posted {posted}</time>}
      </div>
      <h2>{job.title}</h2>
      <button className={`save-job-button ${isSaved ? "is-saved" : ""}`} type="button" onClick={() => onToggleSave(job)} disabled={isSaving} aria-pressed={isSaved}>
        {isSaving ? "Saving…" : isSaved ? "Saved · Remove" : "Save job"}
      </button>
      <div className="discovery-job-meta"><strong>{job.company}</strong><span>{job.location}</span>{job.remote && <span className="job-tag remote-tag">Remote</span>}</div>
      {(job.salary || job.experience_level) && <div className="job-tags job-detail-tags">
        {job.salary && <span className="job-tag">Salary: {job.salary}</span>}
        {job.experience_level && <span className="job-tag">{job.experience_level.replace(/\b\w/g, (letter) => letter.toUpperCase())} level</span>}
      </div>}
      {labels.length > 0 && <div className="job-tags">{labels.map((label) => <span className="job-tag" key={label}>{label}</span>)}</div>}
      <div className="match-explanation">
        {job.match_score === null ? <p className="match-not-ready">Add skills, target roles, or preferences to your career profile to see a personalized match score.</p> : <>
          <strong className="match-score-badge">Profile match: {job.match_score}%</strong>
          <p className="match-score-note">Weighted using the profile details you have saved.</p>
          <ul>{job.match_reasons.map((reason) => <li className={reason.matched ? "match-positive" : "match-neutral"} key={reason.signal}>
            <span>{reason.label} · {reason.points} pts</span>
            <small>{reason.detail}</small>
          </li>)}</ul>
        </>}
      </div>
      {job.description && <p className="discovery-job-description">{job.description}</p>}
      <a className="job-open-link" href={job.url} target="_blank" rel="noopener noreferrer">View job on {job.source} <span aria-hidden="true">↗</span></a>
    </article>
  );
}

export default function JobsPage() {
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [location, setLocation] = useState("");
  const [remote, setRemote] = useState("");
  const [jobType, setJobType] = useState("");
  const [company, setCompany] = useState("");
  const [experienceLevel, setExperienceLevel] = useState("");
  const [postedWithinDays, setPostedWithinDays] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [salaryMax, setSalaryMax] = useState("");
  const [salaryCurrency, setSalaryCurrency] = useState("USD");
  const [salaryPeriod, setSalaryPeriod] = useState("unspecified");
  const [source, setSource] = useState("all");
  const [jobs, setJobs] = useState([]);
  const [nextPage, setNextPage] = useState(null);
  const [visibleCount, setVisibleCount] = useState(24);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [savedIds, setSavedIds] = useState(() => new Set());
  const [savingIds, setSavingIds] = useState(() => new Set());

  useEffect(() => {
    getSavedJobs().then((result) => setSavedIds(new Set(result.jobs.map(({ job }) => job.id)))).catch(() => {});
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [query]);

  const filters = useMemo(() => ({
    q: debouncedQuery,
    location: location.trim(),
    remote: remote === "remote" ? true : remote === "onsite" ? false : undefined,
    job_type: jobType.trim(),
    company: company.trim(),
    experience_level: experienceLevel,
    posted_within_days: postedWithinDays,
    salary_min: salaryMin,
    salary_max: salaryMax,
    salary_currency: salaryMin || salaryMax ? salaryCurrency.trim().toUpperCase() : "",
    salary_period: salaryMin || salaryMax ? salaryPeriod : "",
    source,
  }), [debouncedQuery, location, remote, jobType, company, experienceLevel, postedWithinDays, salaryMin, salaryMax, salaryCurrency, salaryPeriod, source]);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError("");
    setJobs([]);
    setNextPage(null);
    setVisibleCount(24);
    getJobs({ ...filters, page: 1 }).then((result) => {
      if (!current) return;
      setJobs(result.jobs);
      setTotal(result.total);
      setNextPage(result.next_page);
    }).catch((requestError) => {
      if (current) setError(requestError.message || "Could not load job listings.");
    }).finally(() => {
      if (current) setLoading(false);
    });
    return () => { current = false; };
  }, [filters]);

  async function loadMore() {
    if (visibleCount < jobs.length) {
      setVisibleCount((count) => count + 24);
      return;
    }
    if (nextPage === null || loadingMore) return;
    setLoadingMore(true);
    setError("");
    try {
      const result = await getJobs({ ...filters, page: nextPage });
      setJobs((current) => {
        const ids = new Set(current.map((job) => job.id));
        return [...current, ...result.jobs.filter((job) => !ids.has(job.id))];
      });
      setTotal((count) => count + result.total);
      setNextPage(result.next_page);
      setVisibleCount((count) => count + 24);
    } catch (requestError) {
      setError(requestError.message || "Could not load more job listings.");
    } finally {
      setLoadingMore(false);
    }
  }

  async function toggleSaved(job) {
    setSavingIds((current) => new Set(current).add(job.id));
    setError("");
    try {
      if (savedIds.has(job.id)) {
        await removeSavedJob(job.id);
        setSavedIds((current) => { const next = new Set(current); next.delete(job.id); return next; });
      } else {
        await saveJob(job);
        setSavedIds((current) => new Set(current).add(job.id));
      }
    } catch (requestError) {
      setError(requestError.message || "Could not update saved jobs.");
    } finally {
      setSavingIds((current) => { const next = new Set(current); next.delete(job.id); return next; });
    }
  }

  const visibleJobs = jobs.slice(0, visibleCount);
  const canLoadMore = visibleCount < jobs.length || nextPage !== null;

  return (
    <section className="jobs-page">
      <div className="eyebrow"><span className="live-dot" /> LIVE JOB SEARCH</div>
      <h1>Discover jobs</h1>
      <p className="profile-intro">Search listings from Arbeitnow and global remote roles from Remotive. Salary and experience filters use listing data where available.</p>

      <div className="job-search-filters" role="search">
        <label>Keywords
          <input type="search" placeholder="Title, company, skill, or keyword" value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <label>Location
          <input type="search" placeholder="City or region" value={location} onChange={(event) => setLocation(event.target.value)} />
        </label>
        <label>Workplace
          <select value={remote} onChange={(event) => setRemote(event.target.value)}><option value="">Any</option><option value="remote">Remote</option><option value="onsite">Not marked remote</option></select>
        </label>
        <label>Job type
          <input type="search" placeholder="Full time, entry…" value={jobType} onChange={(event) => setJobType(event.target.value)} />
        </label>
        <label>Company
          <input type="search" placeholder="Company name" value={company} onChange={(event) => setCompany(event.target.value)} />
        </label>
        <label>Experience level
          <select value={experienceLevel} onChange={(event) => setExperienceLevel(event.target.value)}><option value="">Any level</option><option value="internship">Internship</option><option value="entry">Entry</option><option value="mid">Mid-level</option><option value="senior">Senior</option><option value="lead">Lead / Principal</option></select>
        </label>
        <label>Date posted
          <select value={postedWithinDays} onChange={(event) => setPostedWithinDays(event.target.value)}><option value="">Any time</option><option value="1">Past 24 hours</option><option value="7">Past week</option><option value="14">Past 2 weeks</option><option value="30">Past month</option><option value="90">Past 3 months</option></select>
        </label>
        <label>Minimum salary
          <input type="number" min="1" step="any" placeholder="No minimum" value={salaryMin} onChange={(event) => setSalaryMin(event.target.value)} />
        </label>
        <label>Maximum salary
          <input type="number" min="1" step="any" placeholder="No maximum" value={salaryMax} onChange={(event) => setSalaryMax(event.target.value)} />
        </label>
        <label>Salary currency
          <input type="text" maxLength="3" pattern="[A-Za-z]{3}" title="Enter a three-letter currency code, such as USD or EUR" value={salaryCurrency} onChange={(event) => setSalaryCurrency(event.target.value.toUpperCase())} />
        </label>
        <label>Salary period
          <select value={salaryPeriod} onChange={(event) => setSalaryPeriod(event.target.value)}><option value="unspecified">Period not stated</option><option value="year">Per year</option><option value="month">Per month</option><option value="hour">Per hour</option></select>
        </label>
        <label>Source
          <select value={source} onChange={(event) => setSource(event.target.value)}><option value="all">All sources</option><option value="arbeitnow">Arbeitnow</option><option value="remotive">Remotive</option></select>
        </label>
      </div>
      {(salaryMin || salaryMax) && <p className="job-filter-help">Salary bounds only match listings with a parsed {salaryCurrency || "currency"} range marked “{salaryPeriod === "unspecified" ? "period not stated" : `per ${salaryPeriod}`}”.</p>}

      <div className="job-results-heading"><strong>{loading ? "Searching…" : `${total} ${total === 1 ? "listing" : "listings"} in these source pages`}</strong><span>Results link to the original listing.</span></div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {loading ? <p role="status" className="jobs-empty-state">Loading live jobs…</p> : visibleJobs.length === 0 ? <p className="jobs-empty-state">No listings match these filters. Try a broader keyword or location.</p> : (
        <div className="discovery-job-list">{visibleJobs.map((job) => <JobCard key={job.id} job={job} isSaved={savedIds.has(job.id)} isSaving={savingIds.has(job.id)} onToggleSave={toggleSaved} />)}</div>
      )}
      {!loading && canLoadMore && <button className="load-more-jobs" type="button" onClick={loadMore} disabled={loadingMore}>{loadingMore ? "Loading…" : "Load more jobs"}</button>}
      <footer className="jobs-attribution">Listings provided by <a href="https://www.arbeitnow.com" target="_blank" rel="noopener noreferrer">Arbeitnow</a> and <a href="https://remotive.com/remote-jobs" target="_blank" rel="noopener noreferrer">Remotive</a>. Remotive listings may be delayed by 24 hours. Verify details on the original posting.</footer>
    </section>
  );
}
