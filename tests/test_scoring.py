from ytkw.scoring import tfidf, burst, final_score

def test_scoring_monotonic():
    n_docs = 100
    tf1 = tfidf(tf=10, df=10, n_docs=n_docs)
    tf2 = tfidf(tf=20, df=10, n_docs=n_docs)
    assert tf2 > tf1

    b1 = burst(tf_now=10, tf_base=1)
    b2 = burst(tf_now=20, tf_base=1)
    assert b2 > b1

    s1 = final_score(tf1, b1, video_count=2, a=1, b=2, c=1)
    s2 = final_score(tf2, b2, video_count=3, a=1, b=2, c=1)
    assert s2 > s1
