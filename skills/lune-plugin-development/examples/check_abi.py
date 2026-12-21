"""Run only against your own local hls.rs build. Loading a .so executes code."""
import ctypes as c
import sys

lib = c.CDLL(sys.argv[1])
lib.plugin_api_version.restype = c.c_uint32
assert lib.plugin_api_version() == 2
clean = lib.plugin_clean_playlist
clean.argtypes = [c.c_char_p, c.c_char_p]
clean.restype = c.c_void_p
lib.plugin_free.argtypes = [c.c_void_p]
lib.plugin_free.restype = None
base = b'https://example.org/demo.m3u8'
original = b'#EXTM3U\n#EXTINF:2,\nmain.ts\n#EXT-X-ENDLIST\n'
marked = original.replace(b'#EXT-X-ENDLIST', b'#DEMO-BEGIN\n#EXTINF:2,\nspot.ts\n#DEMO-END\n#EXT-X-ENDLIST')
assert not clean(original, base)
ptr = clean(marked, base)
assert ptr
try:
    assert c.string_at(ptr) == original
finally:
    lib.plugin_free(ptr)
print('ABI v2 checks passed')
