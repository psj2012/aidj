// 豆包语音合成 3.0 的 9 个中文音色（id 直接给引擎的 set_config voice_id 用）

export interface Voice {
  id: string;
  name: string;
  desc: string;
  meta?: string;
}

export const VOICES: Voice[] = [
  { id: 'multi_male_youyoujunzi_v3_uranus_bigtts', name: '悠悠君子', desc: '男 · 豆包同款', meta: '100 Hz · 7.7s' },
  { id: 'multi_male_m191_v3_uranus_bigtts', name: '云舟', desc: '男', meta: '117 Hz · 7.1s' },
  { id: 'multi_male_taocheng_v3_uranus_bigtts', name: '小天', desc: '男', meta: '129 Hz · 5.9s' },
  { id: 'multi_male_yangguangqingnian_v3_uranus_bigtts', name: '阳光青年', desc: '男' },
  { id: 'multi_female_tuanzi_v3_uranus_bigtts', name: '团子', desc: '女' },
  { id: 'multi_female_wenrouxiaoya_v3_uranus_bigtts', name: '温柔小雅', desc: '女', meta: '234 Hz · 9.1s' },
  { id: 'multi_female_zhixingnv_v3_uranus_bigtts', name: '知性女声', desc: '女', meta: '229 Hz · 6.6s' },
  { id: 'multi_female_xinlingjitang_v3_uranus_bigtts', name: '心灵鸡汤', desc: '女' },
  { id: 'multi_female_sichuandialectfemalevoicedb_3_v3_uranus_bigtts', name: '安逸川妹', desc: '四川话', meta: '235 Hz · 7.3s' },
];

export const DEFAULT_HOST_VOICE = VOICES[0].id;
export const DEFAULT_PARTNER_VOICE = 'multi_female_wenrouxiaoya_v3_uranus_bigtts';

export function voiceName(id: string): string {
  return VOICES.find((v) => v.id === id)?.name ?? id;
}

export function voiceLabel(id: string): string {
  const v = VOICES.find((x) => x.id === id);
  return v ? `${v.name} 3.0` : id;
}
