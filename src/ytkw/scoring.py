import math

def tfidf(tf: int, df: int, n_docs: int) -> float:
    # tf * log(N/(df+1))
    if tf <= 0 or n_docs <= 0:
        return 0.0
    return float(tf) * math.log(float(n_docs) / float(df + 1))

def burst(tf_now: int, tf_base: int) -> float:
    return math.log((tf_now + 1.0) / (tf_base + 1.0))

def final_score(tfidf_v: float, burst_v: float, video_count: int, a: float, b: float, c: float) -> float:
    return a * tfidf_v + b * burst_v + c * math.log(video_count + 1.0)
