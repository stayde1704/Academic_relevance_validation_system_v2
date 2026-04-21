import React, { useState, useEffect } from "react";

function FiltersPanel({ filters, setFilters }) {
  const [localFilters, setLocalFilters] = useState(filters);

  useEffect(() => {
    setLocalFilters(filters);
  }, [filters]);

  const updateLocalFilter = (key, value) => {
    setLocalFilters((prev) => ({ ...prev, [key]: value }));
  };

  const applyFilters = () => setFilters(localFilters);

  const resetFilters = () => {
    const defaultFilters = {
      status: "all",
      openAccess: false,
      yearFrom: "",
      yearTo: "",
      mlRelevance: "all",
      sortBy: "default",
      sortOrder: "desc",
    };
    setLocalFilters(defaultFilters);
    setFilters(defaultFilters);
  };

  return (
    <div className="left-panel">
      <h3>Filters</h3>

      {/* STATUS */}
      <div className="filter-section">
        <strong>Link Status</strong>
        {[
          ["all", "Show All"],
          ["relevant_only", "Verified Only"],
          ["hide_irrelevant", "Hide Invalid"],
        ].map(([val, label]) => (
          <label className="filter-item" key={val}>
            <input
              type="radio"
              name="status"
              checked={localFilters.status === val}
              onChange={() => updateLocalFilter("status", val)}
            />
            {label}
          </label>
        ))}
      </div>

      {/* ML RELEVANCE */}
      <div className="filter-section">
        <strong>ML Relevance</strong>
        {[
          ["all", "Show All"],
          ["ml_relevant", "Highly Relevant"],
          ["ml_less_relevant", "Moderately Relevant"],
          ["ml_irrelevant", "Low Relevance"],
        ].map(([val, label]) => (
          <label className="filter-item" key={val}>
            <input
              type="radio"
              name="mlRelevance"
              checked={localFilters.mlRelevance === val}
              onChange={() => updateLocalFilter("mlRelevance", val)}
            />
            {label}
          </label>
        ))}
      </div>

      {/* ACCESS */}
      <div className="filter-section">
        <strong>Access</strong>
        <label className="filter-item">
          <input
            type="checkbox"
            checked={localFilters.openAccess}
            onChange={(e) => updateLocalFilter("openAccess", e.target.checked)}
          />
          Open Access Only
        </label>
      </div>

      {/* YEAR RANGE */}
      <div className="filter-section">
        <strong>Year Range</strong>
        <input
          type="number"
          placeholder="From"
          value={localFilters.yearFrom}
          onChange={(e) => updateLocalFilter("yearFrom", e.target.value)}
        />
        <input
          type="number"
          placeholder="To"
          value={localFilters.yearTo}
          onChange={(e) => updateLocalFilter("yearTo", e.target.value)}
        />
      </div>

      {/* SORT */}
      <div className="filter-section">
        <select
          value={localFilters.sortBy}
          onChange={(e) => updateLocalFilter("sortBy", e.target.value)}
        >
          <option value="default">Default</option>
          <option value="relevance">Relevance</option>
          <option value="year">Year</option>
          <option value="citations">Citations</option>
          <option value="title">Title (A-Z)</option>
        </select>
        <div style={{ marginTop: "6px" }}>
          {["asc", "desc"].map((order) => (
            <label className="filter-item" key={order}>
              <input
                type="radio"
                name="sortOrder"
                checked={localFilters.sortOrder === order}
                onChange={() => updateLocalFilter("sortOrder", order)}
              />
              {order === "asc" ? "Ascending" : "Descending"}
            </label>
          ))}
        </div>
      </div>

      <div className="filter-actions">
        <button className="apply-btn" onClick={applyFilters}>
          Apply Filters
        </button>
        <button className="reset-btn" onClick={resetFilters}>
          Reset
        </button>
      </div>
    </div>
  );
}

export default FiltersPanel;
