import React from "react";

function ReferenceCard({ reference }) {
  const {
    title,
    year,
    doi,
    url,
    status,
    ml_relevance,
    open_access,
    source,
    authors,
  } = reference;

  const validationLabel = {
    pending: "Pending...",
    broken: "Broken Link",
    invalid_metadata: "Invalid Metadata",
    valid: "Verified",
  };

  const mlLabel = {
    pending: "Analyzing...",
    skipped: "—",
    ml_relevant: "Highly Relevant",
    ml_less_relevant: "Moderately Relevant",
    ml_irrelevant: "Less Relevant",
  };

  const isOA = open_access?.is_oa;
  const verificationLinks = reference.verification_links || {};
  const confidence = reference.confidence_percent;
  const docTypeLabel = reference.doc_type_label || null;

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
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: "2px",
          }}
        >
          <div className="oa-indicator">{isOA ? "🔓" : "🔒"}</div>
          {docTypeLabel && (
            <span
              style={{
                fontSize: "0.8rem",
                color: "#6b7280",
                textAlign: "center",
                lineHeight: "1.2",
              }}
            >
              {docTypeLabel.split(" ").map((word, i) => (
                <span key={i} style={{ display: "block" }}>
                  {word}
                </span>
              ))}
            </span>
          )}
        </div>
      </div>

      <div className="card-content">
        <h3>{title || "Title Not Available"}</h3>

        {/* Journal */}
        <div>
          <strong>Venue : </strong>{" "}
          {reference.venue || reference.source?.name || "—"}
        </div>

        {year && (
          <div>
            <strong>Year:</strong> {year}
          </div>
        )}

        {authors?.length > 0 && (
          <div>
            <strong>Authors:</strong> {authors.slice(0, 4).join(", ")}
            {authors.length > 4 ? ", et al." : ""}
          </div>
        )}

        {doi && (
          <div>
            <strong>DOI:</strong> {doi}
          </div>
        )}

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
            <strong>Status:</strong> {validationLabel[status] || "Pending"}
          </div>
          {ml_relevance !== "skipped" && (
            <div className={`ml-status ml-${ml_relevance}`}>
              <strong>Relevance:</strong>{" "}
              {mlLabel[ml_relevance] || ml_relevance}
              {confidence !== undefined && (
                <span style={{ marginLeft: "8px", color: "#6b7280" }}>
                  ({confidence}%)
                </span>
              )}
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
