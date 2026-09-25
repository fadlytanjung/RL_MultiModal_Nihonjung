"""KANJIDIC2 parsing (doc 21 §4 / scripts.load_kanjidic)."""
from scripts.load_kanjidic import parse_kanjidic

# Trimmed two-character KANJIDIC2 doc: 人 (affix kun markers) + 勉 (okurigana dot).
XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<kanjidic2>
  <character>
    <literal>\xe4\xba\xba</literal>
    <misc><stroke_count>2</stroke_count><stroke_count>3</stroke_count></misc>
    <reading_meaning><rmgroup>
      <reading r_type="ja_on">\xe3\x82\xb8\xe3\x83\xb3</reading>
      <reading r_type="ja_on">\xe3\x83\x8b\xe3\x83\xb3</reading>
      <reading r_type="ja_kun">\xe3\x81\xb2\xe3\x81\xa8</reading>
      <reading r_type="ja_kun">-\xe3\x82\x8a</reading>
      <reading r_type="pinyin">ren2</reading>
      <meaning>person</meaning>
      <meaning m_lang="fr">personne</meaning>
    </rmgroup></reading_meaning>
  </character>
  <character>
    <literal>\xe5\x8b\x89</literal>
    <misc><stroke_count>10</stroke_count></misc>
    <reading_meaning><rmgroup>
      <reading r_type="ja_on">\xe3\x83\x99\xe3\x83\xb3</reading>
      <reading r_type="ja_kun">\xe3\x81\xa4\xe3\x81\xa8.\xe3\x82\x81\xe3\x82\x8b</reading>
      <meaning>exertion</meaning>
      <meaning>endeavor</meaning>
    </rmgroup></reading_meaning>
  </character>
</kanjidic2>"""


def test_parses_readings_meaning_strokes():
    t = parse_kanjidic(XML)
    assert t["人"]["on_yomi"] == ["ジン", "ニン"]
    assert t["人"]["meaning_en"] == "person"  # first English, French ignored
    assert t["人"]["strokes"] == 2  # first stroke_count wins


def test_strips_affix_markers_keeps_okurigana_dot():
    t = parse_kanjidic(XML)
    assert t["人"]["kun_yomi"] == ["ひと", "り"]      # "-り" → "り"
    assert t["勉"]["kun_yomi"] == ["つと.める"]        # okurigana dot preserved


def test_only_english_meanings_used():
    t = parse_kanjidic(XML)
    assert t["勉"]["meaning_en"] == "exertion"  # first of multiple English meanings
