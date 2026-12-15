import { useEffect, useState } from 'react';
import { toast, requestAudition } from '../lib/toast';
import {
  DEFAULT_HOST_VOICE,
  DEFAULT_PARTNER_VOICE,
  VOICES,
  voiceLabel,
  voiceName,
} from '../lib/voices';
import type { HostInfo, SendFn } from '../types';

interface HostsPageProps {
  hosts: HostInfo[];
  send: SendFn;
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
  auditionLabel: string;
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
  auditionLabel,
  note,
}: HostCardProps) {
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
              onClick={() => requestAudition(`${name} · ${voiceName(voice)} 3.0`)}
            >
              {auditionLabel}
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

export default function HostsPage({ hosts, send }: HostsPageProps) {
  // 阿哲：以引擎 state.hosts[0].voice_id 为准；引擎 apply_config 只支持切换主主持
  const [azheVoice, setAzheVoice] = useState(DEFAULT_HOST_VOICE);
  const [manVoice, setManVoice] = useState(DEFAULT_PARTNER_VOICE);

  useEffect(() => {
    const v = hosts[0]?.voice_id;
    if (v) setAzheVoice(v);
  }, [hosts]);

  const [azheSentence, setAzheSentence] = useState('凌晨一点多，成都的雨刚停。接下来这首，别急着听懂它。');
  const [manSentence, setManSentence] = useState('凌晨一点多，成都的雨刚停。接下来这首，别急着听懂它。');
  const [azheStyle, setAzheStyle] = useState(
    '四十岁上下，男声偏低沉，语速慢。像老听众一样聊细节，不煽情，被搭档拆台也不急。',
  );
  const [manStyle, setManStyle] = useState(
    '二十七八岁，声音软但有主意。反应快，爱接话、打趣、替听众问问题，偶尔故意拆阿哲的台。',
  );

  const changeAzheVoice = (id: string) => {
    setAzheVoice(id);
    if (send('set_config', { voice_id: id })) {
      toast(`已切换阿哲的音色：${voiceLabel(id)}`);
    }
  };

  const changeManVoice = (id: string) => {
    setManVoice(id);
    toast(`小满的音色只保存在本地：引擎暂只支持切换主主持（${voiceName(id)}）`, 'warn');
  };

  return (
    <div className="page page-narrow">
      <HostCard
        orb="azhe"
        name="阿哲"
        badge="主主持"
        badgeCls="accent"
        meta="100 Hz · 偏慢"
        voice={azheVoice}
        onVoice={changeAzheVoice}
        sentence={azheSentence}
        onSentence={setAzheSentence}
        style={azheStyle}
        onStyle={setAzheStyle}
        auditionLabel="试听"
        note="选新音色会立刻发给引擎；试听目前需要引擎支持，不会播放伪造的音频。"
      />

      <HostCard
        orb="xiaoman"
        name="小满"
        badge="搭档"
        meta="234 Hz · 偏快"
        voice={manVoice}
        onVoice={changeManVoice}
        sentence={manSentence}
        onSentence={setManSentence}
        style={manStyle}
        onStyle={setManStyle}
        auditionLabel="试听"
        note="小满的音色与性格暂时只保存在本地，不发给引擎。"
      />

      <section className="card">
        <h4 className="sec-title">
          音色库 · 点一下即试听
          <span className="sec-note">9 个中文 3.0 音色</span>
        </h4>
        {VOICES.map((v) => (
          <div className="vrow" key={v.id}>
            <button
              type="button"
              className="mini"
              onClick={() => requestAudition(`${v.name} 3.0`)}
              aria-label={`试听 ${v.name}`}
              title="试听（占位）"
            >
              ▶
            </button>
            <span className="vname">{v.name}</span>
            <span className="vdesc">· {v.desc}</span>
            {v.id === azheVoice ? <span className="badge accent">阿哲在用</span> : null}
            {v.id === manVoice ? <span className="badge partner">小满在用</span> : null}
            <span className="vmeta">{v.meta ?? '—'}</span>
          </div>
        ))}
        <div className="hint">
          试听需要引擎支持：真实实现会用自己的句子走同一条合成链路（第二次点有缓存）。当前只弹提示，不播放任何假音频。
        </div>
      </section>
    </div>
  );
}
