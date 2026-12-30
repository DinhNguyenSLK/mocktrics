from mocktrics.core.privacy import redact_fields, redact_pii


def test_redact_nested_profile_preserves_evidence():
    profile = {
        "full_name": "Trần An",
        "history": [{"gender": "female", "years": 3, "evidence": "Built APIs"}],
        "portrait": "binary",
        "Quê quán": "Hà Nội",
        "birthYear": 2002,
        "phoneNumber": "0901234567",
    }
    assert redact_fields(profile) == {
        "history": [{"years": 3, "evidence": "Built APIs"}]
    }
    assert "full_name" in profile


def test_labelled_text_and_contacts():
    text = (
        "Họ tên: Trần An | Tôn giáo: mẫu\n"
        "DOB: 1995-05-14\nHeight: 170cm\n"
        "https://linkedin.com/in/person\n"
        "demo@exam\u200bple.org, 0901 234 567\n2020 - 2024: API engineer"
    )
    result = redact_pii(text)
    for value in ("Trần An", "mẫu", "1995", "170", "linkedin", "demo", "0901"):
        assert value not in result.text
    assert "2020 - 2024: API engineer" in result.text
    assert {"email", "phone", "full_name", "religion"} <= set(result.fields)
    assert redact_pii(result.text).text == result.text


def test_inline_details_and_structured_text():
    result = redact_fields({"note": "Nguyễn Văn An, 22 tuổi. Built a REST API."})
    assert "Nguyễn" not in result["note"]
    assert "22" not in result["note"]
    assert "REST API" in result["note"]
