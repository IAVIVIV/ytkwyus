import re

_URL_RE = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")
_PHONE_RE = re.compile(r"\b\d{9,12}\b")
_REPEAT_RE = re.compile(r"(.)\1{2,}", re.UNICODE)

def clean_text(s: str) -> str:
    if not s:
        return ""
    s = s.strip()
    s = _URL_RE.sub(" ", s)
    s = _PHONE_RE.sub(" ", s)
    s = s.replace("#", " ").replace("@", " ")
    s = s.lower()
    s = _REPEAT_RE.sub(r"\1\1", s)
    s = re.sub(r"[^\w\sàáạảãăắằặẳẵâấầậẩẫđèéẹẻẽêếềệểễìíịỉĩòóọỏõôốồộổỗơớờợởỡùúụủũưứừựửữỳýỵỷỹ]", " ", s)
    s = _WS_RE.sub(" ", s).strip()
    return s

VI_STOPWORDS = {
    "là","và","của","cho","các","một","những","được","đang","rất","cũng","để","với","trong","khi","này","đó",
    "thì","lại","từ","ở","ra","vào","đến","nên","vì","do","trên","dưới","hay","như","đã","sẽ","đi","nữa","thôi",
    "mình","bạn","anh","em","chị","tôi","tao","mày","tụi","chúng","nó","họ"
}
