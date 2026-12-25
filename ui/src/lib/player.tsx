import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { api, unwrap } from "./api";

/** What the player needs to know about a song: its id plus labels to show. */
export interface PlayableSong {
  fileId: string;
  title: string;
  artist?: string | null;
}

interface PlayerState {
  song: PlayableSong | null;
  playing: boolean;
  loading: boolean;
  position: number;
  duration: number;
  error: string | null;
}

interface PlayerApi extends PlayerState {
  /** Start a song, or pause/resume it if it is already the current one. */
  toggle: (song: PlayableSong) => void;
  seek: (seconds: number) => void;
  stop: () => void;
}

const PlayerContext = createContext<PlayerApi | null>(null);

/** After a fresh link failed too, wait this long before trying another: the file itself may be the problem. */
const RETRY_AFTER_MS = 30_000;

async function playLink(fileId: string): Promise<string> {
  const link = unwrap(
    await api.GET("/api/web/library/file/{file_id}/play-link", { params: { path: { file_id: fileId } } }),
  );
  return link.url;
}

/** One audio element for the whole app, so playback continues across pages. */
export function PlayerProvider({ children }: { children: ReactNode }) {
  const audio = useRef<HTMLAudioElement | null>(null);
  const lastRetry = useRef(-Infinity);
  // Which start() is current: a slow link or an interrupted play() of an earlier song must not touch the later one.
  const latest = useRef(0);
  const [state, setState] = useState<PlayerState>({
    song: null,
    playing: false,
    loading: false,
    position: 0,
    duration: 0,
    error: null,
  });

  const start = useCallback(async (song: PlayableSong, at = 0, play = true) => {
    const element = audio.current;
    if (!element) return;
    const mine = ++latest.current;
    setState({ song, playing: false, loading: true, position: at, duration: 0, error: null });
    try {
      const link = await playLink(song.fileId);
      if (mine !== latest.current) return;
      element.src = link;
      element.currentTime = at;
      if (play) await element.play();
      else setState((current) => ({ ...current, loading: false }));
      if ("mediaSession" in navigator) {
        navigator.mediaSession.metadata = new MediaMetadata({
          title: song.title,
          artist: song.artist ?? undefined,
          album: "Nomarr",
        });
      }
    } catch (error) {
      if (mine !== latest.current) return;
      setState((current) => ({
        ...current,
        loading: false,
        error: error instanceof Error ? error.message : "Could not play this song",
      }));
    }
  }, []);

  const toggle = useCallback(
    (song: PlayableSong) => {
      const element = audio.current;
      if (!element) return;
      if (state.song?.fileId === song.fileId && !state.error) {
        if (element.paused) void element.play();
        else element.pause();
        return;
      }
      lastRetry.current = -Infinity;
      void start(song);
    },
    [start, state.song, state.error],
  );

  const seek = useCallback((seconds: number) => {
    if (audio.current) audio.current.currentTime = seconds;
  }, []);

  const stop = useCallback(() => {
    latest.current++;
    const element = audio.current;
    if (element) {
      element.pause();
      element.removeAttribute("src");
      element.load();
    }
    setState({ song: null, playing: false, loading: false, position: 0, duration: 0, error: null });
  }, []);

  useEffect(() => {
    if (!("mediaSession" in navigator)) return;
    navigator.mediaSession.setActionHandler("play", () => void audio.current?.play());
    navigator.mediaSession.setActionHandler("pause", () => audio.current?.pause());
    navigator.mediaSession.setActionHandler("stop", stop);
  }, [stop]);

  const value = useMemo(() => ({ ...state, toggle, seek, stop }), [state, toggle, seek, stop]);

  return (
    <PlayerContext.Provider value={value}>
      {children}
      <audio
        ref={audio}
        preload="metadata"
        onPlay={() => setState((s) => ({ ...s, playing: true, loading: false }))}
        onPause={() => setState((s) => ({ ...s, playing: false }))}
        onWaiting={() => setState((s) => ({ ...s, loading: true }))}
        onPlaying={() => setState((s) => ({ ...s, loading: false }))}
        onTimeUpdate={(event) => {
          const position = event.currentTarget.currentTime;
          setState((s) => (Math.abs(s.position - position) >= 0.25 ? { ...s, position } : s));
        }}
        onDurationChange={(event) => {
          const duration = event.currentTarget.duration;
          setState((s) => ({ ...s, duration: Number.isFinite(duration) ? duration : 0 }));
        }}
        onEnded={() => setState((s) => ({ ...s, playing: false, position: s.duration }))}
        onError={() => {
          // A link ends some time after its song, after a sign-out elsewhere and after a server restart:
          // go on from the same place with a new one, playing or paused as it was.
          const song = state.song;
          const now = performance.now();
          if (song && now - lastRetry.current > RETRY_AFTER_MS) {
            lastRetry.current = now;
            void start(song, audio.current?.currentTime ?? 0, state.playing || state.loading);
            return;
          }
          setState((s) => ({
            ...s,
            playing: false,
            loading: false,
            error: "Your browser can't play this file, or it is unavailable.",
          }));
        }}
      />
    </PlayerContext.Provider>
  );
}

export function usePlayer(): PlayerApi {
  const value = useContext(PlayerContext);
  if (!value) throw new Error("usePlayer must be used inside PlayerProvider");
  return value;
}
