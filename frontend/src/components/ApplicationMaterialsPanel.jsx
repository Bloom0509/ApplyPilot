import { useEffect, useState } from "react";
import { deleteMaterialDraft, downloadMaterialDraft, generateMaterialDraft, getMaterialDrafts, updateMaterialDraft } from "../services/api.js";

const labels = { resume: "Resume", cover_letter: "Cover letter" };

export default function ApplicationMaterialsPanel({ application }) {
  const [drafts, setDrafts] = useState([]);
  const [contentEdits, setContentEdits] = useState({});
  const [jobDescription, setJobDescription] = useState(application.job_description || "");
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState("");
  const [savingId, setSavingId] = useState(null);
  const [exporting, setExporting] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    let current = true;
    getMaterialDrafts(application.id).then((result) => {
      if (current) setDrafts(result.drafts);
    }).catch((requestError) => {
      if (current) setError(requestError.message || "Could not load material drafts.");
    }).finally(() => {
      if (current) setLoading(false);
    });
    return () => { current = false; };
  }, [application.id]);

  async function handleGenerate(materialType) {
    setGenerating(materialType);
    setError("");
    setMessage("");
    try {
      const draft = await generateMaterialDraft({
        application_id: application.id,
        material_type: materialType,
        job_description: jobDescription || undefined,
      });
      setDrafts((current) => [draft, ...current]);
      setContentEdits((current) => ({ ...current, [draft.id]: draft.content }));
      setMessage(`${labels[materialType]} draft created. Review the details before using it.`);
    } catch (requestError) {
      setError(requestError.message || "Could not generate this draft.");
    } finally {
      setGenerating("");
    }
  }

  async function handleSave(draft, reviewed) {
    setSavingId(draft.id);
    setError("");
    setMessage("");
    try {
      const updated = await updateMaterialDraft(draft.id, {
        content: contentEdits[draft.id] ?? draft.content,
        ...(reviewed ? { reviewed: true } : {}),
      });
      setDrafts((current) => current.map((item) => item.id === updated.id ? updated : item));
      setContentEdits((current) => ({ ...current, [updated.id]: updated.content }));
      setMessage(reviewed ? "Draft saved and marked reviewed." : "Draft changes saved. Review it again before use.");
    } catch (requestError) {
      setError(requestError.message || "Could not save this draft.");
    } finally {
      setSavingId(null);
    }
  }

  async function handleExport(draft, format) {
    const exportKey = String(draft.id) + "-" + format;
    setExporting(exportKey);
    setError("");
    setMessage("");
    try {
      const { blob, filename } = await downloadMaterialDraft(draft.id, format);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setMessage(format.toUpperCase() + " downloaded.");
    } catch (requestError) {
      setError(requestError.message || ("Could not export this draft as " + format.toUpperCase() + "."));
    } finally {
      setExporting("");
    }
  }

  async function handleDelete(draft) {
    setSavingId(draft.id);
    setError("");
    try {
      await deleteMaterialDraft(draft.id);
      setDrafts((current) => current.filter((item) => item.id !== draft.id));
      setContentEdits((current) => { const next = { ...current }; delete next[draft.id]; return next; });
    } catch (requestError) {
      setError(requestError.message || "Could not delete this draft.");
    } finally {
      setSavingId(null);
    }
  }

  return (
    <details className="application-materials-panel">
      <summary>Resume and cover-letter drafts</summary>
      <p className="materials-review-note">Drafts use your saved profile details and the job description below. Edit and review every statement before using it. Reviewed drafts can be downloaded as PDF or DOCX. Nothing is submitted or shared.</p>
      <label className="materials-job-description">Job description for tailoring
        <textarea rows="5" maxLength="30000" value={jobDescription} onChange={(event) => setJobDescription(event.target.value)} placeholder="Paste the job description for more relevant skills and role details." />
      </label>
      <div className="materials-generate-actions">
        <button className="save-job-button" type="button" onClick={() => handleGenerate("resume")} disabled={Boolean(generating)}>{generating === "resume" ? "Generating…" : "Create resume draft"}</button>
        <button className="save-job-button" type="button" onClick={() => handleGenerate("cover_letter")} disabled={Boolean(generating)}>{generating === "cover_letter" ? "Generating…" : "Create cover-letter draft"}</button>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {message && <p className="form-success" role="status">{message}</p>}
      {loading ? <p className="materials-empty">Loading drafts…</p> : drafts.length === 0 ? <p className="materials-empty">No drafts yet. Choose a format above to create one.</p> : (
        <div className="materials-draft-list">
          {drafts.map((draft) => {
            const content = contentEdits[draft.id] ?? draft.content;
            const changed = content !== draft.content;
            return (
              <article className="material-draft-card" key={draft.id}>
                <div className="material-draft-heading">
                  <strong>{labels[draft.material_type]} for {draft.title} · {draft.company}</strong>
                  <span className={draft.reviewed_at && !changed ? "review-state is-reviewed" : "review-state"}>{draft.reviewed_at && !changed ? "Reviewed" : changed ? "Unsaved edits" : "Needs review"}</span>
                </div>
                <textarea aria-label={`${labels[draft.material_type]} draft content`} rows="18" maxLength="75000" value={content} onChange={(event) => setContentEdits((current) => ({ ...current, [draft.id]: event.target.value }))} />
                <div className="material-draft-actions">
                  <button className="primary-button" type="button" onClick={() => handleSave(draft, false)} disabled={savingId === draft.id || !changed}>{savingId === draft.id ? "Saving…" : "Save edits"}</button>
                  <button className="save-job-button" type="button" onClick={() => handleSave(draft, true)} disabled={savingId === draft.id || Boolean(draft.reviewed_at && !changed)}>{changed ? "Save and mark reviewed" : "Mark reviewed"}</button>
                  <button className="secondary-button" type="button" onClick={() => handleExport(draft, "pdf")} disabled={!draft.reviewed_at || changed || Boolean(exporting) || savingId === draft.id}>{exporting === String(draft.id) + "-pdf" ? "Preparing PDF…" : "Download PDF"}</button>
                  <button className="secondary-button" type="button" onClick={() => handleExport(draft, "docx")} disabled={!draft.reviewed_at || changed || Boolean(exporting) || savingId === draft.id}>{exporting === String(draft.id) + "-docx" ? "Preparing DOCX…" : "Download DOCX"}</button>
                  <button className="application-remove-button" type="button" onClick={() => handleDelete(draft)} disabled={savingId === draft.id}>Delete draft</button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </details>
  );
}
