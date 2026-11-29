from app.services.summarizer import extractive_summary


def test_summary_uses_only_sentences_from_source():
    source = "The first sentence is here. The second follows. A third statement closes."
    summary = extractive_summary(source, 2)
    assert summary == "The first sentence is here. The second follows."


def test_empty_text_returns_empty_summary():
    assert extractive_summary("   ") == ""


def test_sentence_limit_is_bounded():
    source = "One. Two. Three. Four. Five. Six."
    result = extractive_summary(source, 100)
    assert result == "One. Two. Three. Four. Five."
