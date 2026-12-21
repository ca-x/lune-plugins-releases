//! Demonstrates the ABI on a synthetic fixture. Only a publisher-specific,
//! complete and exact marker block can be removed. Unknown input is untouched.
use std::ffi::{CStr, CString, c_char};
const INSERT: &str = "\n#DEMO-BEGIN\n#EXTINF:2,\nspot.ts\n#DEMO-END\n";
fn clean(raw: &str) -> Option<String> {
    if !raw.starts_with("#EXTM3U\n") || !raw.contains(INSERT) || !raw.ends_with("#EXT-X-ENDLIST\n")
    {
        return None;
    }
    let result = raw.replacen(INSERT, "\n", 1);
    (result.contains("#EXTINF:") && !result.contains("#DEMO-")).then_some(result)
}
#[unsafe(no_mangle)]
pub extern "C" fn plugin_api_version() -> u32 {
    2
}
/// # Safety
/// Non-null inputs must point to live, NUL-terminated UTF-8 strings for this call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn plugin_clean_playlist(
    input: *const c_char,
    base: *const c_char,
) -> *mut c_char {
    std::panic::catch_unwind(|| {
        if input.is_null() || base.is_null() {
            return None;
        }
        // SAFETY: the host owns the input until the function returns.
        let raw = unsafe { CStr::from_ptr(input) }.to_str().ok()?;
        Some(CString::new(clean(raw)?).ok()?.into_raw())
    })
    .ok()
    .flatten()
    .unwrap_or(std::ptr::null_mut())
}
/// # Safety
/// Pass only a still-owned pointer returned by this library, exactly once.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn plugin_free(value: *mut c_char) {
    if !value.is_null() {
        // SAFETY: paired with CString::into_raw above.
        drop(unsafe { CString::from_raw(value) });
    }
}
#[test]
fn preserve_ordinary_and_ambiguous_segments() {
    let ordinary = "#EXTM3U\n#EXTINF:2,\nspot.ts\n#EXT-X-ENDLIST\n";
    assert_eq!(clean(ordinary), None);
    let marked = ordinary.replace("\n#EXT-X-ENDLIST", &format!("{INSERT}#EXT-X-ENDLIST"));
    assert_eq!(clean(&marked).as_deref(), Some(ordinary));
    assert!(clean(&marked.replace("#DEMO-END", "")).is_none());
}
