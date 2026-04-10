import requests

def check_link(url, doi=None):
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html"
    }
    try:
        if doi:
            url = f"https://doi.org/{doi}"
        r = requests.get(
            url,
            headers=headers,
            allow_redirects=True,
            timeout=3  # reduced from 8
        )
        return r.status_code < 500
    except requests.exceptions.RequestException:
        return False


def verify_metadata(doi):
    if not doi:
        return False
    try:
        url = f"https://api.crossref.org/works/{doi}"
        r = requests.get(url, timeout=3)  # reduced from 5
        return r.status_code == 200
    except:
        return False


def evaluate_reference(paper_url, paper_doi):
    # Skip HTTP check entirely if no URL and no DOI
    if not paper_url and not paper_doi:
        return "invalid_metadata"

    link_ok = check_link(paper_url, doi=paper_doi)
    if not link_ok:
        return "broken"

    metadata_ok = verify_metadata(paper_doi)
    if not metadata_ok:
        return "invalid_metadata"

    return "valid"