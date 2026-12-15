"""The redesigned dashboard (/app) handles email links like the classic one."""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def test_app_reads_email_link_before_first_render_and_resolves_it_on_the_server():
    s = open(os.path.join(ROOT, "app_ui", "index.html")).read()
    assert s.index("captureLink();") < s.rindex("render();")
    assert s.index("const LINK_KEY=") < s.index("captureLink();")
    for t in ("/api/links/resolve", "data-linkswitch", "This email link is for a different ConstructBid account", "handleLink();"):
        assert t in s
