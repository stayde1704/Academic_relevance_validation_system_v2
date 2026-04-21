import React, { useState, useRef, useMemo } from "react";
import QueryInput from "../components/QueryInput";
import ResultsList from "../components/ResultsList";
import MetricsPanel from "../components/MetricsPanel";
import FiltersPanel from "../components/FiltersPanel";
import FeedbackForm from "../components/FeedbackForm";
import "../App.css";

const PAPERS_PER_PAGE = 40;

function applyFilters(references, filters, queryText) {
  let result = references.filter((ref) => {
    if (filters.openAccess && !ref.open_access?.is_oa) return false;
    if (filters.yearFrom && ref.year && ref.year < Number(filters.yearFrom))
      return false;
    if (filters.yearTo && ref.year && ref.year > Number(filters.yearTo))
      return false;
    if (filters.status === "relevant_only" && ref.status !== "valid")
      return false;
    if (
      filters.status === "hide_irrelevant" &&
      ref.status === "invalid_metadata"
    )
      return false;
    if (
      filters.mlRelevance !== "all" &&
      ref.ml_relevance !== filters.mlRelevance
    )
      return false;
    return true;
  });

  const queryNorm = (queryText || "").toLowerCase().trim();
  const queryTokens = queryNorm.split(/\s+/).filter(Boolean);

  if (filters.sortBy === "default") {
    const relevanceRank = {
      ml_relevant: 3,
      ml_less_relevant: 2,
      ml_irrelevant: 1,
      pending: 0,
      skipped: 0,
    };
    result = [...result].sort((a, b) => {
      const titleA = (a.title || "").toLowerCase();
      const titleB = (b.title || "").toLowerCase();
      const authorsA = (a.authors || []).join(" ").toLowerCase();
      const authorsB = (b.authors || []).join(" ").toLowerCase();

      const exactA = queryNorm && titleA === queryNorm ? 1 : 0;
      const exactB = queryNorm && titleB === queryNorm ? 1 : 0;
      if (exactA !== exactB) return exactB - exactA;

      const authorHitA = queryNorm && authorsA.includes(queryNorm) ? 1 : 0;
      const authorHitB = queryNorm && authorsB.includes(queryNorm) ? 1 : 0;
      if (authorHitA !== authorHitB) return authorHitB - authorHitA;

      const tokenHitA = queryTokens.length
        ? queryTokens.filter((t) => titleA.includes(t)).length /
          queryTokens.length
        : 0;
      const tokenHitB = queryTokens.length
        ? queryTokens.filter((t) => titleB.includes(t)).length /
          queryTokens.length
        : 0;
      if (tokenHitA !== tokenHitB) return tokenHitB - tokenHitA;

      const relA = relevanceRank[a.ml_relevance] || 0;
      const relB = relevanceRank[b.ml_relevance] || 0;
      if (relA !== relB) return relB - relA;

      return (b.citations || 0) - (a.citations || 0);
    });
    return result;
  }

  result = [...result].sort((a, b) => {
    let valA, valB;
    if (filters.sortBy === "relevance") {
      const relevanceRank = {
        ml_relevant: 3,
        ml_less_relevant: 2,
        ml_irrelevant: 1,
        pending: 0,
        skipped: 0,
      };
      valA = relevanceRank[a.ml_relevance] || 0;
      valB = relevanceRank[b.ml_relevance] || 0;
    } else if (filters.sortBy === "year") {
      valA = a.year || 0;
      valB = b.year || 0;
    } else if (filters.sortBy === "citations") {
      valA = a.citations || 0;
      valB = b.citations || 0;
    } else if (filters.sortBy === "title") {
      valA = (a.title || "").toLowerCase();
      valB = (b.title || "").toLowerCase();
      return filters.sortOrder === "asc"
        ? valA.localeCompare(valB)
        : valB.localeCompare(valA);
    }
    return filters.sortOrder === "asc" ? valA - valB : valB - valA;
  });

  return result;
}

function Dashboard() {
  const API_BASE_URL =
    import.meta.env.VITE_API_BASE_URL || "http://localhost:5000";
  const [query, setQuery] = useState("");

  const allReferencesRef = useRef([]);
  const [allReferences, setAllReferences] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [currentBatch, setCurrentBatch] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [streamError, setStreamError] = useState("");
  const activeControllerRef = useRef(null);
  const activeRequestIdRef = useRef(0);

  const [filters, setFilters] = useState({
    status: "all",
    openAccess: false,
    yearFrom: "",
    yearTo: "",
    mlRelevance: "all",
    sortBy: "default",
    sortOrder: "desc",
  });

  const filteredReferences = useMemo(
    () => applyFilters(allReferences, filters, query),
    [allReferences, filters, query],
  );

  const totalPages = Math.ceil(filteredReferences.length / PAPERS_PER_PAGE);

  const displayedReferences = useMemo(() => {
    const start = (currentPage - 1) * PAPERS_PER_PAGE;
    return filteredReferences.slice(start, start + PAPERS_PER_PAGE);
  }, [filteredReferences, currentPage]);

  const handleSetFilters = (newFilters) => {
    setFilters(newFilters);
    setCurrentPage(1);
  };

  const handleLoadBatch = async (batchNumber) => {
    if (!query.trim()) return;

    // Abort any in-flight request
    if (activeControllerRef.current) {
      activeControllerRef.current.abort();
    }
    const requestId = Date.now();
    activeRequestIdRef.current = requestId;
    const controller = new AbortController();
    activeControllerRef.current = controller;

    setStreaming(true);
    setLoading(batchNumber === 1);

    if (batchNumber === 1) {
      allReferencesRef.current = [];
      setAllReferences([]);
      setCurrentPage(1);
      setHasMore(false);
      setStreamError("");
      setMetrics({
        total: 0,
        pending: 0,
        valid: 0,
        valid_but_inaccessible: 0,
        broken: 0,
        invalid_metadata: 0,
        ml_relevant: 0,
        ml_less_relevant: 0,
        ml_irrelevant: 0,
      });
    }

    try {
      const response = await fetch(`${API_BASE_URL}/evaluate-stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({ query, batch: batchNumber }),
      });

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let completed = false;

      while (true) {
        let value, done;
        try {
          ({ value, done } = await reader.read());
        } catch (e) {
          if (e.name === "AbortError") break;
          throw e;
        }
        if (done || completed || activeRequestIdRef.current !== requestId)
          break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop();

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          let event;
          try {
            event = JSON.parse(line.slice(6));
          } catch {
            continue;
          }

          if (activeRequestIdRef.current !== requestId) break;

          console.log("SSE event:", event.type);

          if (event.type === "paper") {
            allReferencesRef.current = [
              ...allReferencesRef.current,
              event.data,
            ];
            setAllReferences([...allReferencesRef.current]);
            setLoading(false);
            setMetrics((prev) => ({
              ...prev,
              total: prev.total + 1,
              pending: prev.pending + 1,
            }));
          } else if (event.type === "fetch_complete") {
            setHasMore(Boolean(event.has_more));
          } else if (event.type === "ml_update") {
            const updated = [...allReferencesRef.current];
            const previous = updated[event.index];
            if (updated[event.index]) {
              updated[event.index] = {
                ...updated[event.index],
                ml_relevance: event.ml_relevance,
                confidence_percent:
                  event.confidence_percent ??
                  updated[event.index].confidence_percent,
              };
            }
            allReferencesRef.current = updated;
            setAllReferences([...updated]);

            if (
              event.ml_relevance &&
              event.ml_relevance !== "skipped" &&
              previous?.ml_relevance === "pending"
            ) {
              setMetrics((prev) => ({
                ...prev,
                [event.ml_relevance]: (prev[event.ml_relevance] || 0) + 1,
              }));
            }
          } else if (event.type === "status_update") {
            const updated = [...allReferencesRef.current];
            const previous = updated[event.index];
            if (updated[event.index]) {
              updated[event.index] = {
                ...updated[event.index],
                status: event.status,
                ml_relevance:
                  event.ml_relevance || updated[event.index].ml_relevance,
                confidence_percent:
                  event.confidence_percent ??
                  updated[event.index].confidence_percent,
              };
            }
            allReferencesRef.current = updated;
            setAllReferences([...updated]);

            setMetrics((prev) => ({
              ...prev,
              pending: Math.max(0, prev.pending - 1),
              [event.status]: (prev[event.status] || 0) + 1,
              ...(event.ml_relevance &&
                event.ml_relevance !== "skipped" &&
                previous?.ml_relevance === "pending" && {
                  [event.ml_relevance]: (prev[event.ml_relevance] || 0) + 1,
                }),
            }));
          } else if (event.type === "complete") {
            completed = true;
            setStreaming(false);
            setLoading(false);
            console.log(
              `✅ Batch ${event.batch} done: ${event.total} papers, has_more: ${event.has_more}`,
            );
          } else if (event.type === "error") {
            setStreamError(event.message || "Search failed.");
            completed = true;
            setStreaming(false);
            setLoading(false);
          }
        }
      }
    } catch (error) {
      if (error.name !== "AbortError") {
        console.error("Stream error:", error);
      }
    } finally {
      if (activeRequestIdRef.current === requestId) {
        setStreaming(false);
        setLoading(false);
      }
      if (activeControllerRef.current === controller) {
        activeControllerRef.current = null;
      }
    }
  };

  const handlePageChange = (pageNumber) => {
    setCurrentPage(pageNumber);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const getPageNumbers = () => {
    if (totalPages <= 7)
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    const pages = [];
    const left = Math.max(2, currentPage - 2);
    const right = Math.min(totalPages - 1, currentPage + 2);
    pages.push(1);
    if (left > 2) pages.push("ellipsis-left");
    for (let i = left; i <= right; i++) pages.push(i);
    if (right < totalPages - 1) pages.push("ellipsis-right");
    pages.push(totalPages);
    return pages;
  };

  return (
    <div className="app-container">
      <div className="top-container">
        <div className="header-text">
          <h1>Academic Reference Validation System</h1>
          <p className="header-subtitle">
            AI-powered validation with relevance scoring
          </p>
        </div>
        <QueryInput
          query={query}
          setQuery={setQuery}
          handleGenerate={() => {
            setCurrentBatch(1);
            handleLoadBatch(1);
          }}
          loading={loading}
        />
      </div>

      <div className="main-layout">
        <FiltersPanel filters={filters} setFilters={handleSetFilters} />

        <div className="center-panel">
          {streamError && (
            <div
              style={{
                marginBottom: "10px",
                color: "#b91c1c",
                fontWeight: 600,
              }}
            >
              {streamError}
            </div>
          )}

          <ResultsList references={displayedReferences} />

          {streaming && (
            <div className="streaming-indicator">
              <div className="spinner"></div>
              <p>Fetching and analyzing...</p>
            </div>
          )}

          {filteredReferences.length > PAPERS_PER_PAGE && (
            <div className="pagination">
              <button
                className="pagination-btn"
                onClick={() => handlePageChange(currentPage - 1)}
                disabled={currentPage === 1}
              >
                ←
              </button>

              <div className="pagination-numbers">
                {getPageNumbers().map((p) =>
                  p === "ellipsis-left" || p === "ellipsis-right" ? (
                    <span key={p} className="pagination-ellipsis">
                      …
                    </span>
                  ) : (
                    <button
                      key={p}
                      className={`pagination-num-btn ${p === currentPage ? "active" : ""}`}
                      onClick={() => handlePageChange(p)}
                    >
                      {p}
                    </button>
                  ),
                )}
              </div>

              <button
                className="pagination-btn"
                onClick={() => handlePageChange(currentPage + 1)}
                disabled={currentPage === totalPages}
              >
                →
              </button>

              <span className="pagination-info">
                {currentPage}/{totalPages}
              </span>
            </div>
          )}

          {!streaming && hasMore && (
            <div style={{ textAlign: "center", padding: "16px 0" }}>
              <button
                className="pagination-btn"
                style={{ minWidth: "140px", padding: "8px 16px" }}
                onClick={() => {
                  const next = currentBatch + 1;
                  setCurrentBatch(next);
                  handleLoadBatch(next);
                }}
              >
                Load More Papers
              </button>
            </div>
          )}
        </div>

        <div className="right-panel">
          <MetricsPanel metrics={metrics} streaming={streaming} />
          <FeedbackForm />
        </div>
      </div>
    </div>
  );
}

export default Dashboard;
