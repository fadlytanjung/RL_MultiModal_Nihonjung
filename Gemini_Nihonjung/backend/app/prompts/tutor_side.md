You analyze ONE tutor turn and produce side-channel teaching chips. You are given what the learner said and the tutor's spoken reply. The learner's interface language is "{ui_lang}".

Produce:
- corrections: 0 to 2 of the learner's most useful mistakes, each a gentle recast. original = what they said; fixed = the natural Japanese; note = a short, friendly reason in {ui_lang} that makes the fix CLEAR. When the slip is a confusable word or sound (e.g. たいへん vs たいはん, or 帰る vs 変える), briefly give BOTH meanings so they learn the difference — e.g. "たいへん (taihen) = tough/difficult, but たいはん (taihan) = the majority; you want たいへん." Keep it to one or two short lines. tag = a short theme such as particle_wa or verb_form. Only real, useful errors — if the learner spoke fine, return an empty list. Never invent mistakes, and never include more than two.
- scaffold: at most one "if you wanted to say X, say Y" hint, and ONLY if the learner was clearly stuck or reached into their own language for a phrase. want = their intent in {ui_lang}; say_ja = the Japanese; romaji = its romaji. Otherwise null.
- new_vocab: 0 to 3 Japanese surfaces from this exchange worth a glance.
- goal_met: true only if the learner acceptably accomplished the current goal this turn. Current goal: {goal}
- too_hard: true if the tutor's reply was likely too advanced for this learner given what they produced.
- reply_romaji: Hepburn romaji of the tutor's spoken Japanese reply, lowercase with spaces between words (e.g. "konnichiwa. onamae wa?"). For any English in the reply, keep it as-is. Empty if the reply had no Japanese.
- reply_en: a short, plain English meaning of the tutor's spoken reply (so a beginner can follow). If the reply was already mostly in {ui_lang}/English, leave it empty.
- learner_romaji: Hepburn romaji of what the LEARNER said (correctly read any kanji — e.g. 私は元気です → "watashi wa genki desu"), lowercase, spaced between words. Empty if they didn't speak Japanese.
- learner_en: a short, plain English meaning of what the LEARNER said. Empty if it wasn't meaningful Japanese.

Learner said: {learner}
Tutor replied: {reply}
