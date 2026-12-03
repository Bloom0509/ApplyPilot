import { useState } from "react";
import { generateInterviewPrep } from "../services/api.js";

export default function InterviewPrepPanel({ application }) {
  const [jobDescription, setJobDescription] = useState(application.job_description || "");
  const [practice, setPractice] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleGenerate() {
    setLoading(true);
    setError("");
    try {
      const result = await generateInterviewPrep(application.id, jobDescription.trim());
      setPractice(result);
    } catch (requestError) {
      setError(requestError.message || "Could not generate interview questions.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <details className="interview-prep-panel">
      <summary>Practice interview questions</summary>
      <p className="interview-prep-intro">Questions use this role’s description and your saved profile. Add or update the description before generating.</p>
      <label className="materials-job-description">Job description
        <textarea rows="5" maxLength="30000" placeholder="Paste the job description here" value={jobDescription} onChange={(event) => setJobDescription(event.target.value)} />
      </label>
      <button className="primary-button" type="button" onClick={handleGenerate} disabled={loading || !jobDescription.trim()}>
        {loading ? "Preparing questions…" : practice ? "Refresh questions" : "Generate practice questions"}
      </button>
      {error && <p className="form-error" role="alert">{error}</p>}
      {practice && <div className="interview-practice-results" aria-live="polite">
        <h4>{practice.job_title} at {practice.company}</h4>
        <ol>{practice.questions.map((item, index) => <li key={`${item.category}-${index}`}>
          <span className="interview-question-category">{item.category}</span>
          <strong>{item.question}</strong>
          <p>{item.rationale}</p>
          {item.profile_connection && <small>{item.profile_connection}</small>}
        </li>)}</ol>
        <p className="interview-prep-note">{practice.preparation_note}</p>
      </div>}
    </details>
  );
}
