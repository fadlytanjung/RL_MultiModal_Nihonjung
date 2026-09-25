import { useCallback, useRef, useState } from "react";

import { fetchKanjiSpeak } from "@/entities/card/api";

export function useKanjiAudio(char: string) {
  const [playingKey, setPlayingKey] = useState<string | null>(null);
  const urlRef = useRef<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const play = useCallback(
    async (text: string, key: string) => {
      if (!text.trim()) return;
      setPlayingKey(key);
      try {
        if (audioRef.current) {
          audioRef.current.pause();
          audioRef.current = null;
        }
        const blob = await fetchKanjiSpeak(char, text);
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        const url = URL.createObjectURL(blob);
        urlRef.current = url;
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => setPlayingKey(null);
        audio.onerror = () => setPlayingKey(null);
        await audio.play();
      } catch {
        setPlayingKey(null);
        const ctx = new AudioContext();
        const osc = ctx.createOscillator();
        osc.connect(ctx.destination);
        osc.frequency.value = 440;
        osc.start();
        osc.stop(ctx.currentTime + 0.15);
        window.setTimeout(() => setPlayingKey(null), 200);
      }
    },
    [char],
  );

  const isPlaying = useCallback((key: string) => playingKey === key, [playingKey]);

  return { play, isPlaying, playingKey };
}
