import React from "react";

function QueryInput({ query, setQuery, handleGenerate, loading }) {
  return (
    <div className="query-input">
      <textarea
        className="query-textarea"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder='Enter your research query...'
      />
      <button
        className="generate-button"
        onClick={handleGenerate}
        disabled={loading}
      >
        {loading ? "Processing..." : "Generate"}
      </button>
    </div>
  );
}

export default QueryInput;