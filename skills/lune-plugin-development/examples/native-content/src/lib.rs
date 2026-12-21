//! Build as a source by default, or with --features lists for a separate lists package.
use serde_json::{Value, json};
use std::ffi::{CStr, CString, c_char};

#[cfg(feature = "lists")]
fn dispatch(request: &Value) -> Option<Value> {
    if request["op"] != "lists" {
        return None;
    }
    let mut data: Value = serde_json::from_str(include_str!("../../lists.json")).ok()?;
    if let Some(label) = request["storage"]["label"]
        .as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 120 && !s.chars().any(char::is_control))
    {
        data["lists"][0]["name"] = json!(label);
    }
    Some(data)
}

#[cfg(not(feature = "lists"))]
fn dispatch(request: &Value) -> Option<Value> {
    let params = &request["params"];
    let mut item = json!({"id":"bunny","title":"Big Buck Bunny","year":2008,"type":"movie"});
    match request["op"].as_str()? {
        "categories" => Some(json!([{"id":"short","label":"短片"}])),
        op @ ("browse" | "search") => {
            let matches = if op == "search" {
                item["title"]
                    .as_str()?
                    .to_lowercase()
                    .contains(&params["query"].as_str()?.to_lowercase())
            } else {
                matches!(params["categoryId"].as_str(), None | Some("" | "short"))
            };
            let items = if matches && params["cursor"].is_null() {
                vec![item]
            } else {
                vec![]
            };
            Some(json!({"items":items, "next":null}))
        }
        "detail" if params["id"] == item["id"] => {
            item["playlists"] = json!([{"id":"main","episodes":[{"id":"1","label":"正片"}]}]);
            Some(item)
        }
        "play"
            if params["mediaId"] == item["id"]
                && params["playlistId"] == "main"
                && params["episodeId"] == "1" =>
        {
            // Mux test stream. Use your own authorized media for production.
            Some(
                json!({"streams":[{"url":"https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8","format":"hls"}]}),
            )
        }
        _ => None,
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn plugin_api_version() -> u32 {
    2
}

/// # Safety
/// A non-null input must be a live NUL-terminated string until this call returns.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn plugin_content_call(input: *const c_char) -> *mut c_char {
    std::panic::catch_unwind(|| {
        if input.is_null() {
            return None;
        }
        // SAFETY: the input remains borrowed only during this call.
        let bytes = unsafe { CStr::from_ptr(input) }.to_bytes();
        let result = serde_json::from_slice(bytes)
            .ok()
            .as_ref()
            .and_then(dispatch);
        let response = match result {
            Some(data) => json!({"ok":true,"data":data}),
            None => json!({"ok":false}),
        };
        Some(CString::new(response.to_string()).ok()?.into_raw())
    })
    .ok()
    .flatten()
    .unwrap_or(std::ptr::null_mut())
}

/// # Safety
/// Each non-null pointer must come from this library and be freed exactly once.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn plugin_free(value: *mut c_char) {
    if !value.is_null() {
        // SAFETY: paired with plugin_content_call's CString::into_raw.
        drop(unsafe { CString::from_raw(value) });
    }
}

#[test]
fn rejects_unknown_operations() {
    assert!(dispatch(&json!({"op":"unknown"})).is_none());
}
#[cfg(feature = "lists")]
#[test]
fn label_is_per_request() {
    let custom = dispatch(&json!({"op":"lists","storage":{"label":"A"}})).unwrap();
    let plain = dispatch(&json!({"op":"lists","storage":{}})).unwrap();
    assert_eq!(custom["lists"][0]["name"], "A");
    assert_ne!(plain["lists"][0]["name"], "A");
}
#[cfg(not(feature = "lists"))]
#[test]
fn checks_episode_before_playback() {
    let mut request =
        json!({"op":"play","params":{"mediaId":"bunny","playlistId":"main","episodeId":"1"}});
    assert!(dispatch(&request).is_some());
    request["params"]["episodeId"] = json!("missing");
    assert!(dispatch(&request).is_none());
}
