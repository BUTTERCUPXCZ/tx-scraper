//! Opens a document's source page in the user's browser so they can compare it with the stored text. Only Lawphil
//! pages: anything else is refused here, and the webview has no opener permission of its own.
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

#[tauri::command]
pub fn open_source(app: AppHandle, url: String) -> Result<(), String> {
    if !is_lawphil_page(&url) {
        return Err("only https://lawphil.net pages can be opened".into());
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
}
