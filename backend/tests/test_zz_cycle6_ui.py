"""Every list has words for being empty (found by pressing every control on live staging: an empty Submitted list said "undefined")."""
import os, re
S = open(os.path.join(os.path.dirname(__file__), "..", "app_ui", "index.html")).read()
def test_every_tab_has_an_empty_message():
    tabs = set(re.findall(r"data-tab=\"([a-z]+)\"", S)) | set(re.findall(r"S\.tab===?'([a-z]+)'", S)); block = S[S.index("Nothing saved yet") - 200:S.index("Check SAM.gov to find matches.") + 600]
    assert "submitted:" in block and "||'Nothing here yet'" in block and len(tabs) >= 5

def test_setup_keeps_what_is_typed_when_the_page_redraws_itself():
    """Matches finishing in the background redraw the step. On live staging that wiped a ZIP code as it was typed."""
    assert re.search(r"addEventListener\('input'.*?S\.view==='onboarding'&&P\.company&&/\^ob\[A-Z\]/\.test\(e\.target\.id\)\) obCollect\(\)", S)
    assert "obFromCheck?`<div class=\"igrid\">${field('Business ZIP'" in S and "business_zip:o.zip,max_travel_miles" in S

def test_the_last_card_clears_the_floating_bars_on_phones_and_tablets():
    assert "body:has(.cmpbar,.bulkbar) main{padding-bottom:calc(210px" in S and "html:has(.cmpbar,.bulkbar){scroll-padding-bottom:200px}" in S

def test_a_good_job_about_to_close_is_never_under_nothing_is_waiting():
    i = S.index("const soon=all.filter"); b = S[i:i + 400]
    assert "bucket(x)==='review'" in b and "x.days<=7" in b and ":soonIt?'':`<div class=\"it\">" in S and "att.length+(soonIt?1:0)" in S and "No bids due within a week" not in S

def test_pressing_next_twice_on_a_slow_line_cannot_skip_a_setup_step():
    assert "if(P.obBusy) return;" in S and "o.step=at+1" in S and "o.step++" not in S[S.index("async function obNext"):S.index("async function obNext") + 4500]
