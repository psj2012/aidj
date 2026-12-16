import { useEffect, useRef, useState } from 'react';
import { playBase64Audio, stopAudio } from '../lib/audio';
import { toast } from '../lib/toast';
import {
  DEFAULT_HOST_VOICE,
  DEFAULT_PARTNER_VOICE,
  VOICES,
  voiceLabel,
  voiceName,
} from '../lib/voices';
import type { HostInfo, RequestFn, SendFn } from '../types';

const DEFAULT_AUDITION_TEXT = '你好，这里是夜航船，我是你的电台主持人。';

interface AuditionAck {
  voice_id: string;
  mime: string;
  audio_base64: string;
  duration: number;
}

interface HostsPageProps {
  hosts: HostInfo[];
  send: SendFn;
  request: RequestFn;
}

interface HostCardProps {
  orb: 'azhe' | 'xiaoman';
  name: string;
  badge: string;
  badgeCls?: string;
  meta: string;
  voice: string;
  onVoice: (id: string) => void;
  sentence: string;
  onSentence: (v: string) => void;
  style: string;
  onStyle: (v: string) => void;
  auditionKey: string;
  playingKey: string | null;
  auditioningKey: string | null;
  onAudition: (key: string, voiceId: string, text: string) => void;
  note?: string;
}

function VoiceOptions({ current }: { current: string }) {
  const known = VOICES.some((v) => v.id === current);
  return (
    <>
      {!known && current ? <option value={current}>{current}（当前）</option> : null}
      {VOICES.map((v) => (
        <option key={v.id} value={v.id}>
          {v.name} 3.0{v.id === current ? '（当前）' : ''}
        </option>
      ))}
    </>
  );
}

function HostCard({
  orb,
  name,
  badge,
  badgeCls,
  meta,
  voice,
  onVoice,
  sentence,
  onSentence,
  style,
  onStyle,
  auditionKey,
  playingKey,
  auditioningKey,
  onAudition,
  note,
}: HostCardProps) {
  const playing = playingKey === auditionKey;
  const auditioning = auditioningKey === auditionKey;
  return (
    <section className="card">
      <div className="host">
        <div className={`orb ${orb}`} aria-hidden="true" />
        <div className="host-body">
          <div className="host-head">
            <b className="host-name">{name}</b>
            <span className={`badge${badgeCls ? ` ${badgeCls}` : ''}`}>{badge}</span>
            <span className="spacer" />
            <span className="meta-line">{meta}</span>
          </div>

          <div className="host-controls">
            <select value={voice} onChange={(e) => onVoice(e.target.value)} aria-label={`${name}的音色`}>
              <VoiceOptions current={voice} />
            </select>
            <button
              type="button"
              className="btn"
              onClick={() => onAudition(auditionKey, voice, sentence)}
              title={playing ? '停止试听' : `用「${voiceName(voice)} 3.0」合成这句话`}
            >
              {playing ? '停止' : auditioning ? '合成中…' : '试听'}
            </button>
          </div>
          {note ? <div className="host-note">{note}</div> : null}

          <input
            type="text"
            className="host-sentence"
            value={sentence}
            onChange={(e) => onSentence(e.target.value)}
            placeholder="试听句子（默认给一句真实口播风格的话）"
            aria-label={`${name}的试听句子`}
            spellCheck={false}
          />
          <textarea
            value={style}
            onChange={(e) => onStyle(e.target.value)}
            placeholder="性格（style）"
            aria-label={`${name}的性格`}
            spellCheck={false}
          />
        </div>
      </div>
    </section>
  );
}

export default function HostsPage({ hosts, send, request }: HostsPageProps) {
  // 阿哲 = hosts[0]，小满 = hosts[1]；都以引擎 state.hosts[i].voice_id 为准
  const [azheVoice, setAzheVoice] = useState(DEFAULT_HOST_VOICE);
  const [manVoice, setManVoice] = useState(DEFAULT_PARTNER_VOICE);

  useEffect(() => {
    const v = hosts[0]?.voice_id;
    if (v) setAzheVoice(v);
  }, [hosts]);

  useEffect(() => {
    const v = hosts[1]?.voice_id;
    if (v) setManVoice(v);
  }, [hosts]);

  const [azheSentence, setAzheSentence] = useState(DEFAULT_AUDITION_TEXT);
  const [manSentence, setManSentence] = useState(DEFAULT_AUDITION_TEXT);
  const [azheStyle, setAzheStyle] = useState(
    '四十岁上下，男声偏低沉，语速慢。像老听众一样聊细节，不煽情，被搭档拆台也不急。',
  );
  const [manStyle, setManStyle] = useState(
    '二十七八岁，声音软但有主意。反应快，爱接话、打趣、替听众问问题，偶尔故意拆阿哲的台。',
  );

  // 试听状态：key = `host:0` / `host:1` / `voice:<voice_id>`；同一时间只播一段
  const [playingKey, setPlayingKey] = useState<string | null>(null);
  const [auditioningKey, setAuditioningKey] = useState<string | null>(null);
  const playingRef = useRef<string | null>(null);
  playingRef.current = playingKey;

  useEffect(
    () => () => {
      stopAudio();
    },
    [],
  );

  const changeVoice = (hostIndex: 0 | 1, id: string) => {
    if (hostIndex === 0) setAzheVoice(id);
    else setManVoice(id);
    // 引擎按主持人下标热更新音色（host 0=阿哲，host 1=小满）
    if (send('set_config', { hosts: { [String(hostIndex)]: id } })) {
      toast(`已切换${hostIndex === 0 ? '阿哲' : '小满'}的音色：${voiceLabel(id)}`);
    }
  };

  const audition = async (key: string, voiceId: string, sentence: string) => {
    if (playingRef.current === key) {
      stopAudio();
      setPlayingKey(null);
      return;
    }
    stopAudio();
    setPlayingKey(null);
    setAuditioningKey(key);
    try {
      const data = await request<AuditionAck>('audition', {
        voice_id: voiceId,
        text: (sentence || '').trim() || DEFAULT_AUDITION_TEXT,
      });
      if (!data || !data.audio_base64) throw new Error('引擎没有返回音频');
      const ok = playBase64Audio(data.mime || 'audio/wav', data.audio_base64, () => {
        if (playingRef.current === key) setPlayingKey(null);
      });
      if (!ok) throw new Error('无法播放返回的音频');
      setPlayingKey(key);
    } catch (e) {
      toast(`试听失败：${e instanceof Error ? e.message : String(e)}`, 'warn');
    } finally {
      setAuditioningKey((k) => (k === key ? null : k));
    }
  };

  const librarySentence = azheSentence.trim() || DEFAULT_AUDITION_TEXT;

  return (
    <div className="page page-narrow">
      <HostCard
        orb="azhe"
        name="阿哲"
        badge="主主持"
        badgeCls="accent"
        meta="100 Hz · 偏慢"
        voice={azheVoice}
        onVoice={(id) => changeVoice(0, id)}
        sentence={azheSentence}
        onSentence={setAzheSentence}
        style={azheStyle}
        onStyle={setAzheStyle}
        auditionKey="host:0"
        playingKey={playingKey}
        auditioningKey={auditioningKey}
        onAudition={audition}
        note="选新音色会立刻热更新到引擎；试听走同一条 TTS 合成链路。"
      />

      <HostCard
        orb="xiaoman"
        name="小满"
        badge="搭档"
        meta="234 Hz · 偏快"
        voice={manVoice}
        onVoice={(id) => changeVoice(1, id)}
        sentence={manSentence}
        onSentence={setManSentence}
        style={manStyle}
        onStyle={setManStyle}
        auditionKey="host:1"
        playingKey={playingKey}
        auditioningKey={auditioningKey}
        onAudition={audition}
        note="小满的音色同样会立刻热更新到引擎（host 1）。"
      />

      <section className="card">
        <h4 className="sec-title">
          音色库 · 点一下即试听
          <span className="sec-note">9 个中文 3.0 音色</span>
        </h4>
        {VOICES.map((v) => {
          const key = `voice:${v.id}`;
          const playing = playingKey === key;
          const auditioning = auditioningKey === key;
          return (
            <div className="vrow" key={v.id}>
              <button
                type="button"
                className="mini"
                onClick={() => audition(key, v.id, librarySentence)}
                aria-label={playing ? `停止试听 ${v.name}` : `试听 ${v.name}`}
                title={playing ? '停止试听' : auditioning ? '合成中…' : `试听（${v.name} 3.0）`}
              >
                {playing ? '■' : auditioning ? '…' : '▶'}
              </button>
              <span className="vname">{v.name}</span>
              <span className="vdesc">· {v.desc}</span>
              {v.id === azheVoice ? <span className="badge accent">阿哲在用</span> : null}
              {v.id === manVoice ? <span className="badge partner">小满在用</span> : null}
              <span className="vmeta">{v.meta ?? '—'}</span>
            </div>
          );
        })}
        <div className="hint">
          点 ▶ 用上面的试听句子让引擎用该音色合成一句话（真的走 TTS 出声，同一音色+句子引擎侧会缓存）。
        </div>
      </section>
    </div>
  );
}
