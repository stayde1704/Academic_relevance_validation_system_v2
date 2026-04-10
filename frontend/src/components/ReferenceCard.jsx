import React from "react";

function ReferenceCard({ reference }) {
  const {
    title, year, doi, url, status, ml_relevance,
    open_access, source, citations
  } = reference;

  const validationLabel = {
    pending: "Validating...",
    broken: "Broken Link",
    invalid_metadata: "Invalid Metadata",
    valid: "Verified",
  };

  const mlLabel = {
    pending: "Analyzing...",
    skipped: "—",
    ml_relevant: "Highly Relevant",
    ml_less_relevant: "Moderately Relevant",
    ml_irrelevant: "Low Relevance",
  };

  const isOA = open_access?.is_oa;
  const journalName = source?.name || null;
  const sourceType = source?.type || null;

  // Type pill label
  const typePillMap = {
    "journal": "Journal",
    "repository": "Repository",
    "conference": "Conference",
    "book series": "Book Series",
  };
  const typePill = sourceType ? (typePillMap[sourceType.toLowerCase()] || sourceType) : null;

  function generateBibTex(ref) {
    const key = (ref.title || "citation")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .slice(0, 40);
    const authorField = ref.authors ? ref.authors.join(" and ") : "";
    return `@article{${key},
  title={${ref.title || ""}},
  author={${authorField}},
  journal={${journalName || ""}},
  year={${ref.year || ""}},
  doi={${ref.doi || ""}},
  url={${ref.url || ""}}
}`;
  }

  function downloadBib() {
    const bibtex = generateBibTex(reference);
    const key = (reference.title || "citation")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .slice(0, 40);
    const blob = new Blob([bibtex], { type: "text/plain" });
    const urlObj = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = urlObj;
    link.download = `${key}.bib`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(urlObj);
  }

  return (
    <div className={`reference-card ml-${ml_relevance}`}>

      <div className="card-top-row">
        <div className="oa-indicator">{isOA ? "🔓" : "🔒"}</div>
        {typePill && <span className="type-pill">{typePill}</span>}
      </div>

      <div className="card-content">
        <h3>{title || "Title Not Available"}</h3>

        {/* Journal / Venue */}
        <div>
          <strong>Journal:</strong>{" "}
          {journalName ? (
            <>
              {journalName}
              {/* Scopus badge placeholder — will wire to CSV/API later */}
            </>
          ) : "—"}
        </div>

        {year && <div><strong>Year:</strong> {year}</div>}

        {citations != null && (
          <div><strong>Citations:</strong> {citations}</div>
        )}

        {doi && <div><strong>DOI:</strong> {doi}</div>}

        {url && (
          <div>
            <strong>URL:</strong>{" "}
            <a href={url} target="_blank" rel="noopener noreferrer">
              {url.length > 50 ? url.slice(0, 50) + "..." : url}
            </a>
          </div>
        )}

        <div className="status-row">
          <div className="validation-status">
            <strong>Status:</strong> {validationLabel[status] || status}
          </div>
          {ml_relevance !== "skipped" && (
            <div className={`ml-status ml-${ml_relevance}`}>
              <strong>Relevance:</strong> {mlLabel[ml_relevance] || ml_relevance}
            </div>
          )}
        </div>

        <div className="card-footer">
          <button className="bib-download" onClick={downloadBib}>
            Download Citation
          </button>
        </div>
      </div>
    </div>
  );
}

export default ReferenceCard;