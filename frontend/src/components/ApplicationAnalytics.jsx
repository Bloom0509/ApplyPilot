const statusLabels = {
  interested: "Interested",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};

function pluralize(count, singular, plural = `${singular}s`) {
  return `${count} ${count === 1 ? singular : plural}`;
}

export default function ApplicationAnalytics({ analytics, loading, error }) {
  return (
    <section className="application-analytics" aria-labelledby="application-analytics-title" aria-live="polite">
      <div className="analytics-heading">
        <div>
          <h2 id="application-analytics-title">Application analytics</h2>
          <p>Progress across the applications in your tracker.</p>
        </div>
        {analytics && <span>{pluralize(analytics.total_applications, "application")}</span>}
      </div>

      {loading ? <p className="analytics-empty" role="status">Calculating your application stats…</p> : error ? (
        <p className="form-error" role="alert">{error}</p>
      ) : !analytics || analytics.total_applications === 0 ? (
        <p className="analytics-empty">Add applications to see your status breakdown, response rate, and time to interview.</p>
      ) : (
        <>
          <div className="analytics-metrics">
            <article className="analytics-metric">
              <span>Response rate</span>
              <strong>{analytics.response_rate === null ? "—" : `${analytics.response_rate}%`}</strong>
              <small>{analytics.response_rate === null ? "No submitted applications yet" : `${analytics.responded_count} of ${analytics.submitted_count} submitted received a response`}</small>
            </article>
            <article className="analytics-metric">
              <span>Avg. time to interview</span>
              <strong>{analytics.average_days_to_interview === null ? "—" : `${analytics.average_days_to_interview} days`}</strong>
              <small>{analytics.interview_count ? `Based on ${pluralize(analytics.interview_count, "application")}` : "Add applied and interview dates to measure"}</small>
            </article>
          </div>

          <div className="analytics-status-list" aria-label="Applications by status">
            {analytics.by_status.map(({ status, count }) => {
              const percentage = analytics.total_applications ? (count / analytics.total_applications) * 100 : 0;
              return (
                <div className="analytics-status-row" key={status}>
                  <div className="analytics-status-label"><span>{statusLabels[status] || status}</span><strong>{count}</strong></div>
                  <div className="analytics-bar" role="img" aria-label={`${count} ${statusLabels[status] || status} applications`}>
                    <span style={{ width: `${percentage}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
          <p className="analytics-definition">Response rate counts applied, interviewing, offer, and rejected applications; a response is an interview, offer, or rejection. Time to interview uses the applied and interview dates you record.</p>
        </>
      )}
    </section>
  );
}
