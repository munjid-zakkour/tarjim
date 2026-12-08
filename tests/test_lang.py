"""One language-code rule for the CLI, the web page and the pipeline."""
from __future__ import annotations

import pytest

from tarjim.core.lang import is_lang, lang_tag, split_langs, sub_lang_of
from tarjim.store import Store


def test_is_lang_any_case_two_or_three_letters():
    assert is_lang("ar") and is_lang("AR") and is_lang(" fil ")
    assert not any(is_lang(x) for x in ("a", "arab", "a1", "pt-BR", "", None, "-x"))


def test_split_langs_trims_lowercases_dedupes():
    assert split_langs("AR, en ,,ar") == ["ar", "en"]
    assert split_langs(["FR", " tr "]) == ["fr", "tr"]
    assert split_langs(None) == []


@pytest.mark.parametrize("name, tag, base", [
    ("Talk [id].ar.srt", "ar", "ar"),
    ("Talk.ar-en.srt", "ar-en", "ar"),         # YouTube auto-translation
    ("Mr. Smith.en_US.srt", "en_US", "en"),
    ("ext.pt-BR.raw", "pt-BR", "pt"),
    ("a.b.srt", "b", "und"),                   # one letter is not a language
    ("movie.srt", None, "und"),
])
def test_language_from_file_name(name, tag, base):
    assert lang_tag(name) == tag
    assert sub_lang_of(name) == base


def test_cli_and_web_agree_on_gen_langs():
    pytest.importorskip("fastapi")
    from tarjim.api.server import _opts_from
    from tarjim.cli import _build_opts

    with Store(":memory:") as st:
        assert _build_opts({"gen_langs": "FR, tr"}, st)["gen_langs"] == "fr,tr"
    assert _opts_from({"gen_langs": "FR, tr"})["gen_langs"] == "fr,tr"
    assert "gen_langs" not in _opts_from({"gen_langs": "fr,french"})   # web drops bad input


def test_srt_langs_with_spaces():
    from tarjim.cli import _build_opts

    with Store(":memory:") as st:
        assert _build_opts({"srt_langs": "AR, en"}, st)["file_langs"] == ["ar", "en"]


def test_sub_file_spec_language(tmp_path):
    from tarjim.core.subtitle_steps import load_sub_file

    src = tmp_path / "s.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n", encoding="utf-8")
    assert load_sub_file(f"EN={src}", tmp_path)[0] == "en"   # 'LANG=path', any case
    assert load_sub_file(str(src), tmp_path)[0] == "und"     # no language, nothing to go on
    fr = tmp_path / "fr.srt"
    fr.write_text("1\n00:00:01,000 --> 00:00:02,000\nJe ne sais pas ce que vous voulez.\n",
                  encoding="utf-8")
    assert load_sub_file(str(fr), tmp_path)[0] == "fr"       # a foreign file is not 'Arabic'


def test_guess_lang():
    from tarjim.core.lang import guess_lang
    assert guess_lang("Hello, what is this? I have no idea.") == "en"
    assert guess_lang("¿Qué es lo que quieres? No lo sé.") == "es"
    assert guess_lang("مرحبا كيف حالك؟ هذه مدينة جميلة") == "ar"
    assert guess_lang("سلام، چطوری؟ این کتاب را می‌خوانم.") == "fa"
    assert guess_lang("Привет, как дела?") == "ru"
    assert guess_lang("12345 -- !!") == "und"
