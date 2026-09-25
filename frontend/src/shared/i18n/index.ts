import { useAuthStore } from "@/store/authStore";

export type Lang = "id" | "en";

/**
 * Lightweight app i18n. Strings are keyed once here; components read the active language from
 * the auth store (flipped by the TopBar LangToggle) so switching ID/EN re-renders the whole app
 * — including input placeholders. `{var}` placeholders are filled from `vars`.
 */
const STRINGS = {
  // bottom nav
  "nav.speak": { en: "Practice", id: "Latihan" },
  "nav.translate": { en: "Translator", id: "Translator" },
  "nav.kanji": { en: "Kanji", id: "Kanji" },
  "nav.learn": { en: "Learn", id: "Belajar" },
  "nav.you": { en: "You", id: "Kamu" },

  // per-page onboarding intros
  // streak celebration modal
  "streak.celebrate.days": { en: "days active", id: "hari aktif" },
  "streak.celebrate.title": { en: "You're on fire! 🔥", id: "Lagi semangat! 🔥" },
  "streak.celebrate.subtitle": {
    en: "Streak updated for today. Keep the chain going — come back tomorrow!",
    id: "Streak hari ini diperbarui. Pertahankan rantainya — kembali besok ya!",
  },
  "streak.celebrate.titleNew": { en: "Streak started! 🔥", id: "Streak dimulai! 🔥" },
  "streak.celebrate.cta": { en: "Continue", id: "Lanjut" },

  "intro.profile.title": { en: "Your home base", id: "Markas kamu" },
  "intro.profile.desc": {
    en: "Track your daily streak and energy, and manage your profile here.",
    id: "Pantau streak harian dan energimu, serta atur profil di sini.",
  },
  "intro.kanji.title": { en: "Train your kanji", id: "Latih kanji-mu" },
  "intro.kanji.desc": {
    en: "Type or say the reading. Smart review brings back what you need, spaced over time.",
    id: "Ketik atau ucapkan bacaannya. Ulasan pintar memunculkan yang kamu butuhkan secara berkala.",
  },
  "intro.translator.title": { en: "Talk with anyone", id: "Bicara dengan siapa saja" },
  "intro.translator.desc": {
    en: "Tap your side or theirs, speak, and hear the translation out loud — great for staff and shops.",
    id: "Ketuk sisimu atau lawan bicara, ucapkan, dan dengar terjemahannya — pas untuk staf dan toko.",
  },

  // voice translator
  "translator.you": { en: "You", id: "Kamu" },
  "translator.new": { en: "New", id: "Baru" },
  "translator.empty": {
    en: "Tap a side and speak — the translation appears and plays out loud.",
    id: "Ketuk satu sisi lalu bicara — terjemahannya muncul dan dibacakan.",
  },
  "translator.hint": {
    en: "Tap a side to talk · it stops when you pause",
    id: "Ketuk satu sisi untuk bicara · berhenti saat kamu jeda",
  },
  "translator.thinking": { en: "Translating…", id: "Menerjemahkan…" },
  "translator.connecting": { en: "Connecting…", id: "Menyambungkan…" },
  "translator.left": { en: "{t} left", id: "sisa {t}" },
  "translator.micBlocked": {
    en: "Microphone blocked — allow mic access to talk.",
    id: "Mikrofon diblokir — izinkan akses mik untuk bicara.",
  },
  "translator.errorGeneric": {
    en: "Connection issue — try again.",
    id: "Masalah koneksi — coba lagi.",
  },

  // common
  "common.close": { en: "Close", id: "Tutup" },
  "common.retry": { en: "Retry", id: "Coba lagi" },
  "common.loading": { en: "Loading…", id: "Memuat…" },
  "common.comingSoon": { en: "coming soon", id: "segera hadir" },

  // kanji review
  "kanji.title": { en: "Kanji review", id: "Latihan Kanji" },
  "kanji.dueDeck": { en: "{due} due · {deck} deck", id: "{due} sisa · {deck} kartu" },
  "kanji.sessionProgress": {
    en: "{left} left · {total} this session",
    id: "{left} sisa · {total} sesi",
  },
  "kanji.loading": { en: "Loading your deck…", id: "Memuat dek kamu…" },
  "kanji.loadError": { en: "Could not load cards: {err}", id: "Gagal memuat kartu: {err}" },
  "kanji.noneDue": { en: "No cards due", id: "Tidak ada kartu" },
  "kanji.deckCleared": { en: "Deck cleared!", id: "Dek selesai!" },
  "kanji.sessionComplete": { en: "Session complete!", id: "Sesi selesai!" },
  "kanji.sessionCompleteDetail": {
    en: "You reviewed {count} kanji this round.{more}",
    id: "Kamu meninjau {count} kanji sesi ini.{more}",
  },
  "kanji.sessionMoreDue": {
    en: " {due} more ready to review.",
    id: " {due} kartu lagi siap ditinjau.",
  },
  "kanji.sessionAllCaughtUp": {
    en: " You're all caught up for now.",
    id: " Kamu sudah up to date untuk sekarang.",
  },
  "kanji.doneForToday": { en: "Done for now", id: "Cukup dulu" },
  "kanji.emptyTitle": { en: "All caught up", id: "Sudah selesai semua" },
  "kanji.emptyBody": {
    en: "{deck} kanji in your deck — nothing's ready to review right now. Come back a little later.",
    id: "{deck} kanji di dek kamu — belum ada yang siap ditinjau sekarang. Mampir lagi nanti ya.",
  },
  "kanji.deckInfo": {
    en: "{deck} kanji in your deck · {due} ready",
    id: "{deck} kanji di dek kamu · {due} siap",
  },
  "kanji.deckSettingUp": {
    en: "Your deck is being set up from the material library.",
    id: "Dek kamu sedang disiapkan dari pustaka materi.",
  },
  "kanji.reviewMore": { en: "Review more", id: "Tinjau lagi" },
  "kanji.checkAgain": { en: "Check again", id: "Cek lagi" },
  "kanji.smartOrder": { en: "Smart order", id: "Urutan pintar" },
  "kanji.smartOrderHint": {
    en: "Order cards from your recall history",
    id: "Urutkan kartu dari riwayat ingatanmu",
  },

  // recall panel
  "recall.prompt": { en: "type or speak the reading", id: "ketik atau ucapkan bacaannya" },
  "recall.listening": { en: "listening…", id: "mendengarkan…" },
  "recall.placeholder": { en: "type reading… (hon → ほん)", id: "ketik bacaan… (hon → ほん)" },
  "recall.check": { en: "Check", id: "Cek" },
  "recall.dontKnow": { en: "I don’t know — show answer", id: "Tidak tahu — lihat jawaban" },
  "recall.speak": { en: "Speak your answer", id: "Ucapkan jawabanmu" },
  "recall.stop": { en: "Stop listening", id: "Berhenti mendengarkan" },
  "recall.listenLive": { en: "Listening for your answer", id: "Mendengarkan jawabanmu" },
  "recall.sttEcho": {
    en: "We heard “{heard}” (the kanji) — say the reading, e.g. ひと, or type it below.",
    id: "Yang terdengar “{heard}” (kanji) — ucapkan bacanya, mis. ひと, atau ketik di bawah.",
  },
  "recall.sttEmpty": {
    en: "Couldn't catch that — try again or type your answer.",
    id: "Tidak terdengar — coba lagi atau ketik jawabanmu.",
  },
  "recall.processing": { en: "processing…", id: "memproses…" },
  "recall.sttNoSpeech": {
    en: "No speech detected — tap the mic and speak clearly.",
    id: "Tidak ada suara — ketuk mikrofon dan ucapkan dengan jelas.",
  },
  "recall.sttDenied": {
    en: "Microphone access denied — please allow it in browser settings.",
    id: "Akses mikrofon ditolak — izinkan di pengaturan browser.",
  },
  "recall.sttError": {
    en: "Mic error — try again or type your answer.",
    id: "Error mikrofon — coba lagi atau ketik jawabanmu.",
  },
  "recall.sttQuota": {
    en: "Daily voice limit reached — type your answer instead.",
    id: "Batas suara harian tercapai — ketik jawabanmu saja.",
  },

  // reveal panel
  "reveal.study": { en: "Study this kanji", id: "Pelajari kanji ini" },
  "reveal.attempts": {
    en: "{n} attempts logged for this kanji",
    id: "{n} percobaan tercatat untuk kanji ini",
  },

  // study modal
  "study.tabLearn": { en: "Listen & write", id: "Dengar & tulis" },
  "study.tabExplain": { en: "Explain", id: "Penjelasan" },
  "study.loadingSamples": { en: "Loading samples…", id: "Memuat contoh…" },

  // placeholder feature pages
  "placeholder.back": { en: "Back to home", id: "Kembali ke beranda" },
  "placeholder.default": {
    en: "This feature slice is on the roadmap — check back soon.",
    id: "Fitur ini ada di peta jalan — nantikan ya.",
  },
  "placeholder.speakDesc": {
    en: "Practice conversations with live feedback — your speaking slice is next.",
    id: "Latih percakapan dengan umpan balik langsung — fitur bicara segera hadir.",
  },
  "placeholder.translateDesc": {
    en: "Two-way interpreter for travel and daily life in Japan.",
    id: "Penerjemah dua arah untuk perjalanan dan kehidupan sehari-hari di Jepang.",
  },
  "placeholder.learnDesc": {
    en: "Grammar drills and your RAG tutor — grounded in your materials.",
    id: "Latihan tata bahasa dan tutor RAG — berdasarkan materimu.",
  },

  // quota / genki
  "quota.comeBackTomorrow": {
    en: "Come back tomorrow — your energy refills at midnight.",
    id: "Kembali besok ya — energimu terisi lagi di tengah malam.",
  },
  "quota.tokensBlocked.title": {
    en: "Today's AI energy is used up",
    id: "Energi AI hari ini habis",
  },
  "quota.tokensBlocked.body": {
    en: "Explain, smart order, and other AI features pause until tomorrow. Basic kanji review still works.",
    id: "Penjelasan, urutan pintar, dan fitur AI lain istirahat sampai besok. Latihan kanji dasar tetap bisa.",
  },
  "quota.audioBlocked.title": {
    en: "Today's voice energy is used up",
    id: "Energi suara hari ini habis",
  },
  "quota.audioBlocked.body": {
    en: "Playback and speaking features pause until tomorrow.",
    id: "Putar suara dan fitur bicara istirahat sampai besok.",
  },
  "quota.smartOrderOff": {
    en: "Smart order needs AI energy — back tomorrow",
    id: "Urutan pintar butuh energi AI — besok lagi ya",
  },

  // ── Lessons (path + player, FE 31/32) ──────────────────────────────────────
  "lessons.path.title": { en: "Learn", id: "Belajar" },
  "lessons.empty.title": { en: "Lessons are being prepared", id: "Materi sedang disiapkan" },
  "lessons.empty.body": { en: "Check back soon!", id: "Cek lagi nanti ya!" },
  "lessons.offline": { en: "Connect to the internet to learn.", id: "Sambungkan internet untuk belajar." },
  "lessons.chapterNo": { en: "Chapter {n}", id: "Bab {n}" },
  "lessons.parts": { en: "{done}/{total} lessons", id: "{done}/{total} pelajaran" },
  "lessons.start": { en: "Start", id: "Mulai" },
  "lessons.continue": { en: "Continue", id: "Lanjut" },
  "lessons.replay": { en: "Replay", id: "Ulangi" },
  "lessons.locked.title": { en: "Not unlocked yet", id: "Belum terbuka" },
  "lessons.locked.body": { en: "Finish the previous lesson first.", id: "Selesaikan pelajaran sebelumnya dulu ya." },
  "lessons.locked.ok": { en: "OK", id: "Oke" },
  "lessons.bestAccuracy": { en: "Best: {pct}%", id: "Terbaik: {pct}%" },
  "lessons.popover.count": { en: "{count} questions · +{xp} XP", id: "{count} soal · +{xp} XP" },

  // player
  "lessons.quit.title": { en: "Quit the lesson?", id: "Keluar dari pelajaran?" },
  "lessons.quit.body": { en: "Your progress in this lesson is saved.", id: "Progres di pelajaran ini tersimpan." },
  "lessons.quit.confirm": { en: "Quit", id: "Keluar" },
  "lessons.quit.cancel": { en: "Stay", id: "Lanjut belajar" },
  "lessons.check": { en: "CHECK", id: "PERIKSA" },
  "lessons.next": { en: "CONTINUE", id: "LANJUT" },
  "lessons.correct": { en: "Nicely done!", id: "Bagus sekali!" },
  "lessons.wrong": { en: "Almost!", id: "Hampir benar!" },
  "lessons.yourAnswer": { en: "Your answer:", id: "Jawabanmu:" },
  "lessons.correctAnswer": { en: "Correct answer:", id: "Jawaban benar:" },
  "lessons.meaning": { en: "Meaning", id: "Arti" },
  "lessons.playAudio": { en: "Play audio", id: "Putar suara" },
  "lessons.askWhy": { en: "Why?", id: "Tanya?" },
  "lessons.loadError": { en: "Couldn't load the lesson.", id: "Gagal memuat pelajaran." },

  // instructions per type
  "lessons.inst.mcq": { en: "Complete the sentence", id: "Lengkapi kalimatnya" },
  "lessons.inst.fill_blank": { en: "Fill in the blank", id: "Lengkapi bagian kosong" },
  "lessons.inst.transform": { en: "Change the form", id: "Ubah bentuknya" },
  "lessons.inst.translate_word": { en: "Write it in Japanese", id: "Tulis dalam bahasa Jepang" },
  "lessons.inst.build_sentence": { en: "Build the sentence", id: "Susun kalimat" },
  "lessons.inst.listen_choose": { en: "Tap what you hear", id: "Ketuk yang kamu dengar" },
  "lessons.inst.match_pairs": { en: "Match the pairs", id: "Cocokkan pasangan" },
  "lessons.inst.speak_repeat": { en: "Say this sentence", id: "Ucapkan kalimat ini" },
  "lessons.typeHere": { en: "type here…", id: "ketik di sini…" },
  "lessons.skip": { en: "Skip", id: "Lewati" },
  "lessons.listening": { en: "Listening…", id: "Mendengarkan…" },
  "lessons.speakInstead": { en: "Speak instead", id: "Ucapkan saja" },
  "lessons.typeInstead": { en: "Type instead", id: "Ketik saja" },
  "lessons.explanation": { en: "Explain my answer", id: "Jelaskan jawabanku" },
  "lessons.explain.related": { en: "Related words", id: "Kata terkait" },
  "lessons.explain.empty": { en: "No explanation stored for this item yet.", id: "Belum ada penjelasan untuk soal ini." },
  "lessons.report.flag": { en: "Report a problem", id: "Laporkan masalah" },
  "lessons.matchProgress": { en: "{done}/{total} matched", id: "{done}/{total} cocok" },
  "lessons.tapToBuild": { en: "Tap the words below", id: "Ketuk kata di bawah" },

  // result / report
  "lessons.report.title": { en: "Something wrong?", id: "Ada yang salah?" },
  "lessons.report.wrong_answer": { en: "Wrong answer", id: "Jawaban salah" },
  "lessons.report.bad_audio": { en: "Bad audio", id: "Audio buruk" },
  "lessons.report.typo": { en: "Typo", id: "Salah ketik / typo" },
  "lessons.report.unclear": { en: "Confusing", id: "Membingungkan" },
  "lessons.report.other": { en: "Other", id: "Lainnya" },
  "lessons.report.comment": { en: "comment (optional)", id: "komentar (opsional)" },
  "lessons.report.send": { en: "SEND", id: "KIRIM" },
  "lessons.report.thanks.title": { en: "Thank you!", id: "Terima kasih!" },
  "lessons.report.thanks.body": { en: "Your report will be reviewed before we make changes.", id: "Laporanmu akan ditinjau dulu sebelum kami perbaiki." },

  // completion
  "lessons.done.title": { en: "Lesson complete!", id: "Pelajaran selesai!" },
  "lessons.done.titlePerfect": { en: "Flawless!", id: "Sempurna!" },
  "lessons.done.titleGood": { en: "Great job!", id: "Kerja bagus!" },
  "lessons.done.subtitle": { en: "Keep the momentum going.", id: "Pertahankan semangatnya." },
  "lessons.done.part": { en: "Part {n} of {total}", id: "Bagian {n} dari {total}" },
  "lessons.done.accuracy": { en: "Accuracy", id: "Ketepatan" },
  "lessons.done.time": { en: "Time", id: "Waktu" },
  "lessons.done.perfect": { en: "Perfect! ⭐⭐⭐", id: "Sempurna! ⭐⭐⭐" },
  "lessons.done.nextPart": { en: "Continue", id: "Lanjutkan" },
  "lessons.done.backToPath": { en: "Done", id: "Selesai" },
  "lessons.chapterDone.title": { en: "Chapter complete! 🎊", id: "Bab selesai! 🎊" },
  "lessons.chapterDone.subtitle": { en: "The next chapter is unlocked.", id: "Bab berikutnya terbuka." },

  // AI Tutor (F1)
  "tutor.title": { en: "AI Tutor", id: "Tutor AI" },
  "tutor.entry.title": { en: "Talk with your Japanese companion", id: "Ngobrol dengan teman Jepang-mu" },
  "tutor.entry.subtitle": { en: "Pick a way to chat — or just start talking.", id: "Pilih cara ngobrol — atau langsung bicara." },
  "tutor.entry.freeTalk": { en: "Free talk", id: "Ngobrol bebas" },
  "tutor.entry.roleplay": { en: "Roleplay", id: "Bermain peran" },
  "tutor.entry.levelQ": { en: "How much Japanese do you know?", id: "Seberapa banyak bahasa Jepang yang kamu tahu?" },
  "tutor.level.new": { en: "New", id: "Baru" },
  "tutor.level.some": { en: "Some", id: "Sedikit" },
  "tutor.level.comfy": { en: "Comfy", id: "Lancar" },
  "tutor.status.connecting": { en: "Connecting…", id: "Menyambungkan…" },
  "tutor.status.listening": { en: "Listening…", id: "Mendengarkan…" },
  "tutor.status.thinking": { en: "Thinking…", id: "Berpikir…" },
  "tutor.status.speaking": { en: "Speaking…", id: "Berbicara…" },
  "tutor.takeYourTime": { en: "Take your time…", id: "Santai saja…" },
  "tutor.you": { en: "You", id: "Kamu" },
  "tutor.tutor": { en: "Tutor", id: "Tutor" },
  "tutor.end": { en: "End", id: "Selesai" },
  "tutor.want": { en: 'Want to say "{phrase}"?', id: 'Mau bilang "{phrase}"?' },
  "tutor.pace.slower": { en: "Slowing down a touch 🐢", id: "Pelan-pelan dulu 🐢" },
  "tutor.pace.faster": { en: "Picking up the pace ⚡", id: "Tambah cepat ⚡" },
  "tutor.left": { en: "{t} left", id: "sisa {t}" },
  "tutor.timeLeft": { en: "{t} left in this session", id: "sisa {t} di sesi ini" },
  "tutor.micBlocked": { en: "Microphone blocked — allow mic access to talk.", id: "Mikrofon diblokir — izinkan akses mik untuk bicara." },
  "tutor.errorGeneric": { en: "Something went wrong. Try again?", id: "Ada yang salah. Coba lagi?" },
  "tutor.recap.title": { en: "Nice session! 🎉", id: "Sesi yang bagus! 🎉" },
  "tutor.recap.minutes": { en: "{n} min practiced", id: "{n} mnt latihan" },
  "tutor.recap.wins": { en: "What went well", id: "Yang sudah bagus" },
  "tutor.recap.improve": { en: "To work on next time", id: "Untuk dilatih lain kali" },
  "tutor.recap.tip": { en: "Try this next time", id: "Coba ini lain kali" },
  "tutor.recap.fixes": { en: "Worth remembering", id: "Perlu diingat" },
  "tutor.recap.done": { en: "Done", id: "Selesai" },
  "tutor.quota.title": { en: "Daily limit reached", id: "Batas harian tercapai" },
  "tutor.quota.audioBody": {
    en: "You've used up today's voice time. Let's wrap up this session — your progress is saved.",
    id: "Waktu suara hari ini sudah habis. Mari akhiri sesi ini — progresmu tersimpan.",
  },
  "tutor.quota.tokensBody": {
    en: "You've reached today's usage limit. Let's wrap up this session — your progress is saved.",
    id: "Batas penggunaan hari ini tercapai. Mari akhiri sesi ini — progresmu tersimpan.",
  },
  "tutor.quota.end": { en: "End session", id: "Akhiri sesi" },
  "tutor.answerPrompt": {
    en: "Answer in Japanese — if you're stuck, say it in English and I'll help.",
    id: "Jawab dalam bahasa Jepang — kalau bingung, ucapkan dalam bahasa Inggris dan aku bantu.",
  },
  "tutor.speakOutLoud": { en: "Speak out loud", id: "Bicara dengan lantang" },
  "tutor.tapToStop": { en: "Tap again to stop", id: "Ketuk lagi untuk berhenti" },
  "tutor.tapToSpeak": { en: "Tap to speak", id: "Ketuk untuk bicara" },
  "tutor.dontKnow": { en: "Don't know what to say?", id: "Bingung mau bilang apa?" },
  "tutor.tapHere": { en: "Tap here", id: "Ketuk di sini" },
} as const;

export type StringKey = keyof typeof STRINGS;

export function t(lang: string, key: StringKey, vars?: Record<string, string | number>): string {
  const l: Lang = lang === "id" ? "id" : "en";
  let s: string = STRINGS[key][l];
  if (vars) {
    for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
  }
  return s;
}

/** Active UI language from the persisted auth store. */
export function useLang(): Lang {
  return useAuthStore((s) => (s.user?.ui_lang === "id" ? "id" : "en"));
}
