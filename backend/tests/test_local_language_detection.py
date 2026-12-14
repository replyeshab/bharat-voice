from app.services.local_language_detection import detect_document_language


def test_distinctive_script_can_be_identified_without_a_hosted_provider():
    gujarati = "ગુજરાતી ભાષા અને સાહિત્યના અભ્યાસ માટે આ એક ઉદાહરણ લખાણ છે. " * 8
    result = detect_document_language(gujarati)
    assert result["language"] == "gu"
    assert result["needs_review"] is False


def test_bengali_assamese_shared_script_abstains_on_exact_language():
    bengali = "বাংলা ভাষার এই উদাহরণটি শিক্ষা এবং পাঠ্যবস্তুর জন্য লেখা হয়েছে। " * 8
    result = detect_document_language(bengali)
    assert result["script_family"] == "bn"
    assert result["language"] is None
    assert result["needs_review"] is True
