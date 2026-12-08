//! Opens a document's source page in the user's browser so they can compare it with the stored text. Only Lawphil
//! pages and Supreme Court E-Library Republic Act pages (the fallback source, docs/SPEC-elibrary-fallback.md):
//! anything else is refused here, and the webview has no opener permission of its own.
use tauri::{AppHandle, Url};
use tauri_plugin_opener::OpenerExt;

pub fn is_lawphil_page(raw: &str) -> bool {
    let Ok(url) = Url::parse(raw) else { return false };
    url.scheme() == "https"
        && matches!(url.host_str(), Some("lawphil.net") | Some("www.lawphil.net"))
        && url.port().is_none()
        && url.username().is_empty()
        && url.password().is_none()
}

const ELIBRARY_ORIGIN: &str = "https://elibrary.judiciary.gov.ph/";
const ELIBRARY_ACT_PATH: &str = "/thebookshelf/showdocs/2/";

/// The backend's E-Library policy (app/infrastructure/scrapers/elibrary/url_policy.py), as stored: exact host, no
/// port, no userinfo, no query or fragment, path `/thebookshelf/showdocs/2/<id>` with a digits-only id and no leading
/// zero. The raw prefix is checked too, because parsing drops a default `:443` and lowercases the host.
pub fn is_elibrary_page(raw: &str) -> bool {
    if !raw.starts_with(ELIBRARY_ORIGIN) {
        return false;
    }
    let Ok(url) = Url::parse(raw) else { return false };
    let Some(id) = url.path().strip_prefix(ELIBRARY_ACT_PATH) else { return false };
    url.as_str() == raw
        && url.query().is_none()
        && url.fragment().is_none()
        && !id.is_empty()
        && !id.starts_with('0')
        && id.bytes().all(|b| b.is_ascii_digit())
}

#[tauri::command]
pub fn open_source(app: AppHandle, url: String) -> Result<(), String> {
    if !is_lawphil_page(&url) && !is_elibrary_page(&url) {
        return Err("only https://lawphil.net pages and E-Library Republic Act pages can be opened".into());
    }
    app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_https_lawphil_pages() {
        assert!(is_lawphil_page("https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html"));
        assert!(is_lawphil_page("https://www.lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html"));
        for bad in [
            "http://lawphil.net/x.html", "https://lawphil.net.evil.com/x", "https://evil.com/?lawphil.net",
            "https://user@lawphil.net/x", "https://lawphil.net:8443/x", "file:///etc/passwd", "javascript:alert(1)", "",
        ] {
            assert!(!is_lawphil_page(bad), "{bad}");
        }
    }

    #[test]
    fn e_library_republic_act_pages_only() {
        assert!(is_elibrary_page("https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"));
        // the backend's rejection list (tests/unit/test_elibrary_url_policy.py), plus forms it normalizes before storing
        for bad in [
            "http://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
            "https://elibrary.judiciary.gov.ph.evil.com/thebookshelf/showdocs/2/68014",
            "https://evil.com/thebookshelf/showdocs/2/68014",
            "https://www.elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
            "https://judiciary.gov.ph/thebookshelf/showdocs/2/68014",
            "https://user:pw@elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
            "https://elibrary.judiciary.gov.ph:8443/thebookshelf/showdocs/2/68014",
            "https://elibrary.judiciary.gov.ph:443/thebookshelf/showdocs/2/68014",
            "https://elibrary.judiciary.gov.ph:notaport/thebookshelf/showdocs/2/68014",
            "https://192.0.2.1/thebookshelf/showdocs/2/68014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014?print=1",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocsfriendly/2/68014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/1/68014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/10/68014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/abc",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014/",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/068014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014/extra",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/../1/68014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/%36%38%30%31%34",
            "https://elibrary.judiciary.gov.ph/thebookshelf/2",
            "https://elibrary.judiciary.gov.ph/",
            "file:///etc/passwd",
            "",
            "https://ELibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014#sec100",
            "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/./68014",
            "javascript:alert(1)",
        ] {
            assert!(!is_elibrary_page(bad), "{bad}");
        }
        assert!(!is_lawphil_page("https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"));
    }
}
