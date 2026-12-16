// 试听 / 测试音频：把引擎 ack 里的 base64 wav 播出来。
// 全局单例：同一时间只播一段，切另一个自动停前一个。

let current: HTMLAudioElement | null = null;

export function stopAudio(): void {
  const a = current;
  current = null;
  if (!a) return;
  a.onended = null;
  a.onerror = null;
  try {
    a.pause();
    a.removeAttribute('src');
    a.load();
  } catch {
    /* ignore */
  }
}

export function isPlaying(): boolean {
  return current !== null;
}

/**
 * 播放一段 base64 音频；成功开始播放返回 true。
 * onEnd 在自然播完 / 出错 / 被下一次 play 顶掉时都会以「不再播放」语义回调（同一 handle 才触发）。
 */
export function playBase64Audio(
  mime: string,
  audioBase64: string,
  onEnd?: () => void,
): boolean {
  try {
    stopAudio();
    const audio = new Audio(`data:${mime || 'audio/wav'};base64,${audioBase64}`);
    current = audio;
    const done = () => {
      if (current === audio) {
        current = null;
        onEnd?.();
      }
    };
    audio.onended = done;
    audio.onerror = done;
    void audio.play().catch(done);
    return true;
  } catch {
    return false;
  }
}
