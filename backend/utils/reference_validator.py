import requests

def check_link(url, doi=None):
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html,application/xhtml+xml",
    }

    try:
        target = f"https://doi.org/{doi}" if doi else url
        if not target:
            return "broken"

        try:
            r = requests.head(target, headers=headers, allow_redirects=True, timeout=5)
        except:
            r = None

        # If HEAD failed OR suspicious → fallback to GET
        if (
            r is None or
            r.status_code >= 400 or
            r.status_code in {403, 405, 406}
        ):
            r = requests.get(target, headers=headers, allow_redirects=True, timeout=6)

        # ACCEPT much wider success window
        if 200 <= r.status_code < 500:
            return "accessible"

        return "broken"

    except:
        return "broken"
        

def verify_metadata(doi):
    if not doi:
        return False
    try:
        r = requests.get(f"https://api.crossref.org/works/{doi}", timeout=3)
        return r.status_code == 200
    except:
        return False


def evaluate_reference(paper_url, paper_doi):
    if not paper_doi:
        return "invalid_metadata"

    # Check link first
    link_status = check_link(paper_url, doi=paper_doi)

    if link_status == "restricted":
        return "valid"

    
    metadata_ok = verify_metadata(paper_doi)
    if not metadata_ok:
        if link_status in {"accessible", "restricted"}:
            return "valid"
        return "invalid_metadata"

    if link_status == "accessible":
        return "valid"

    return "broken"