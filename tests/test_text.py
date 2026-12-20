from fiap_extract.text import clean_transcript, decode_bytes, fmt_duration, slugify


def test_decode_falls_back_to_cp1252():
    assert decode_bytes("ação".encode("utf-8")) == "ação"
    assert decode_bytes("ação".encode("cp1252")) == "ação"


def test_slugify():
    assert slugify("Aula 5 - Do Dado à Ação: Alertas&nbsp;e Notificações") == "aula-5-do-dado-a-acao-alertas-e-notificacoes"
    assert slugify("???") == "item"


def test_clean_transcript_splits_on_timestamps():
    raw = "\n   [00:00:00]  Olá   mundo.<div><br /></div>[00:00:27] Segundo&nbsp;trecho<br>continua"
    assert clean_transcript(raw) == "[00:00:00] Olá mundo.\n\n[00:00:27] Segundo trecho continua"


def test_fmt_duration():
    assert fmt_duration(136) == "2m16s"
    assert fmt_duration("3700") == "1h01m"
    assert fmt_duration(None) == "0m00s"
