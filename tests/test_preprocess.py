from ytkw.preprocess import clean_text

def test_clean_text_removes_url_and_phone():
    s = "Hello https://example.com gọi 0912345678 nhé!!!! đẹpppp"
    out = clean_text(s)
    assert "http" not in out
    assert "0912345678" not in out
    assert "đẹppp" not in out
    assert "đẹp" in out
