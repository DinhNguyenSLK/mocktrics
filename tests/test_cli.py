from mocktrics import main


def test_default_greeting(capsys):
    assert main([]) == 0
    assert capsys.readouterr().out == "Hello from mocktrics!\n"


def test_validate_default_corpus(capsys):
    assert main(["validate-knowledge"]) == 0
    output = capsys.readouterr().out
    assert "questions=" in output
    assert "rubrics=" in output


def test_missing_knowledge_returns_error(tmp_path, capsys):
    assert main(["validate-knowledge", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert "Knowledge validation failed" in captured.err
