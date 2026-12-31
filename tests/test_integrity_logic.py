from datetime import datetime, timedelta

from app.integrity import ai_signals, fairness, scorers, text

P = ("The domain name system translates human friendly names into numeric addresses so that browsers can find servers. "
     "When you type a name your computer asks a resolver which checks its cache and then asks other servers until it "
     "finds the answer and returns it quickly.")
NEAR = P.replace("quickly", "immediately")
OTHER = ("Photosynthesis lets plants turn sunlight water and carbon dioxide into sugar and oxygen inside chloroplasts "
         "using chlorophyll which absorbs mostly red and blue light while reflecting green.")

CODE_A = '''def total(nums):
    # add everything up
    result = 0
    for n in nums:
        result += n
    return result

values = [int(x) for x in input().split()]
print(total(values))
'''
CODE_B = '''def add_all(items):
    acc = 0   # running sum
    for it in items:
        acc += it
    return acc

data = [int(t) for t in input().split()]
print(add_all(data))
'''
CODE_C = '''import sys
data = sys.stdin.read().split()
print(sum(int(x) for x in data) * 1)
print("done")
'''


# ------------------------------------------------------------ duplicates
def test_near_duplicate_text_is_found_and_unrelated_text_is_not():
    items = [{"id": 1, "text": P}, {"id": 2, "text": NEAR}, {"id": 3, "text": OTHER}]
    pairs = text.find_duplicates(items, "text", 0.8)
    assert [(p["a"], p["b"]) for p in pairs] == [(1, 2)]
    assert 0.9 < pairs[0]["similarity"] < 1.0 and pairs[0]["exact"] is False


def test_exact_copy_is_marked_exact_and_ignores_case_and_punctuation():
    pairs = text.find_duplicates([{"id": 1, "text": P}, {"id": 2, "text": P.upper().replace(".", "!!")}], "text")
    assert pairs[0]["similarity"] == 1.0 and pairs[0]["exact"] is True


def test_lower_threshold_catches_heavier_rewording():
    reworded = (P.replace("translates", "converts").replace("browsers can find servers", "programs can reach machines")
                .replace("quickly", "fast"))
    items = [{"id": 1, "text": P}, {"id": 2, "text": reworded}]
    assert text.find_duplicates(items, "text", 0.8) == []
    assert len(text.find_duplicates(items, "text", 0.5)) == 1


def test_very_short_answers_are_never_compared():
    assert text.find_duplicates([{"id": 1, "text": "too short"}, {"id": 2, "text": "too short"}], "text") == []


def test_renamed_and_recommented_code_is_an_exact_match_after_normalization():
    assert text.code_tokens(CODE_A) == text.code_tokens(CODE_B)
    pairs = text.find_duplicates([{"id": 1, "text": CODE_A}, {"id": 2, "text": CODE_B}, {"id": 3, "text": CODE_C}], "code")
    assert [(p["a"], p["b"], p["exact"]) for p in pairs] == [(1, 2, True)]


def test_broken_code_falls_back_to_word_tokens():
    assert text.code_tokens("def broken(:\n  print('x'") != []


# ------------------------------------------------------------ AI signals
HUMAN = ("i think dns is basically a phonebook for the internet. you type a name and it looks up the number. "
         "my router keeps a copy so the second visit is faster, which is why changing the dns server on my laptop "
         "once fixed a site that would not load. not totally sure how the caching expires though.")
STOCK = ("DNS is a multifaceted system. Moreover, it plays a crucial role in how the internet works every day. "
         "Furthermore, resolvers cache answers to reduce load on authoritative servers around the world. "
         "In conclusion, it is important to note that the system is a testament to careful design of shared infrastructure.")


def test_assistant_boilerplate_is_likely_even_in_short_text():
    r = ai_signals.analyze("Certainly! Here is a revised explanation of how DNS works for your assignment.")
    assert r["label"] == "likely" and r["signals"][0]["name"] == "llm_boilerplate"
    assert ai_signals.analyze("As an AI language model, I cannot browse the internet.")["label"] == "likely"


def test_plain_human_text_is_not_flagged():
    r = ai_signals.analyze(HUMAN)
    assert r["label"] == "none" and r["signals"] == []


def test_style_signals_alone_never_exceed_possible():
    r = ai_signals.analyze(STOCK)
    assert r["label"] == "possible" and [s["name"] for s in r["signals"]] == ["stock_phrases"]
    uniform = ai_signals.analyze(" ".join(["The server sends the data to the client now."] * 8))
    assert uniform["label"] == "none"  # one weak style signal is not enough


def test_empty_text_and_disclaimer():
    r = ai_signals.analyze("")
    assert r["label"] == "none" and r["words"] == 0 and "never as proof" in r["note"]


# ------------------------------------------------------------ fairness
def test_fairness_warns_when_one_group_is_flagged_far_more_often():
    rows = [("cohort-a", True)] * 10 + [("cohort-a", False)] * 5 + [("cohort-b", False)] * 15
    report = fairness.parity_report(rows)
    by_group = {g["group"]: g for g in report["groups"]}
    assert by_group["cohort-a"]["warning"] is True and by_group["cohort-a"]["ratio_to_overall"] == 2.0
    assert by_group["cohort-b"]["warning"] is False and report["note"] is None


def test_fairness_needs_enough_data_and_groups():
    small = fairness.parity_report([("a", True)] * 3 + [("b", False)] * 3)
    assert not any(g["warning"] for g in small["groups"]) and "10+" in small["note"]
    assert "two" in fairness.parity_report([("a", True)] * 12)["note"]
    assert fairness.parity_report([])["overall_flag_rate"] is None


def test_fairness_no_warning_when_rates_are_similar():
    rows = [("a", True)] * 5 + [("a", False)] * 10 + [("b", True)] * 4 + [("b", False)] * 11
    assert not any(g["warning"] for g in fairness.parity_report(rows)["groups"])


# ------------------------------------------------------------ scorer fraud signals
T0 = datetime(2026, 1, 1)


def test_rubber_stamping_scorer_is_flagged_on_all_three_signals():
    subs = [(T0 + timedelta(seconds=2 * i), (7, 7)) for i in range(12)]
    r = scorers.scorer_fraud_signals(subs)
    assert r["status"] == "flagged"
    assert {s["name"] for s in r["signals"]} == {"repeated_identical_scores", "straight_lining", "implausibly_fast"}


def test_careful_varied_scorer_is_ok():
    subs = [(T0 + timedelta(minutes=3 * i), (i % 10, (i * 3 + 1) % 10)) for i in range(12)]
    assert scorers.scorer_fraud_signals(subs) == {"n": 12, "status": "ok", "signals": []}


def test_too_few_submissions_gives_no_verdict():
    subs = [(T0 + timedelta(seconds=i), (7, 7)) for i in range(5)]
    assert scorers.scorer_fraud_signals(subs)["status"] == "insufficient_data"


def test_single_criterion_rubrics_cannot_straight_line():
    subs = [(T0 + timedelta(minutes=i), (5,)) for i in range(12)]
    names = {s["name"] for s in scorers.scorer_fraud_signals(subs)["signals"]}
    assert "straight_lining" not in names and "repeated_identical_scores" in names


def test_submissions_are_ordered_by_time_before_measuring_gaps():
    subs = [(T0 + timedelta(minutes=5 * i), (i, 9 - i)) for i in range(12)]
    shuffled = subs[::-1]
    assert scorers.scorer_fraud_signals(shuffled)["status"] == "ok"
