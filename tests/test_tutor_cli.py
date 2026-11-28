from sre_agent.tutor_cli import main


def test_the_text_session_sends_each_line_and_prints_the_reply_until_the_learner_quits():
    lines = iter(["startup probe", "it checks the app started", "q"])
    printed, sent = [], []

    def teach(text):
        sent.append(text)
        return {"answer": f"reply to: {text}", "status": "ok"}

    turns = main([], teach=teach, input_fn=lambda prompt="": next(lines), out=printed.append)

    assert (turns, sent) == (2, ["startup probe", "it checks the app started"])
    assert any("reply to: startup probe" in p for p in printed)


def test_the_end_of_input_also_ends_the_session():
    def eof(prompt=""):
        raise EOFError

    assert (
        main([], teach=lambda t: {"answer": "x", "status": "ok"}, input_fn=eof, out=lambda *_: None)
        == 0
    )
