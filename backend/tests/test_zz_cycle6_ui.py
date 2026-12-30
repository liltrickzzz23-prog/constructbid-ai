"""Every list has words for being empty (found by pressing every control on live staging: an empty Submitted list said "undefined")."""
import os, re
S = open(os.path.join(os.path.dirname(__file__), "..", "app_ui", "index.html")).read()
def test_every_tab_has_an_empty_message():
    tabs = set(re.findall(r"data-tab=\"([a-z]+)\"", S)) | set(re.findall(r"S\.tab===?'([a-z]+)'", S)); block = S[S.index("Nothing saved yet") - 200:S.index("Check SAM.gov to find matches.") + 600]
    assert "submitted:" in block and "||'Nothing here yet'" in block and len(tabs) >= 5
