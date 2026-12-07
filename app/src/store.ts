// 회원, 조건, 기록은 이 휴대폰 안(AsyncStorage)에만 저장한다. 서버에는 남기지 않는다.
// 회원가입은 별명만 받는다. 회원마다 조건과 기록을 따로 둔다.
import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import { Platform } from 'react-native';

import type { Conditions, DemoMember, FeedbackItem, Member } from './types';

const K = {
  members: 'momeokji.members',
  current: 'momeokji.current',
  server: 'momeokji.server',
  // 회원 기능이 생기기 전에 쓰던 자리. 처음 열 때 회원 하나로 옮긴다.
  oldConditions: 'momeokji.conditions',
  oldFeedback: 'momeokji.feedback',
};
const mk = (id: string, what: 'conditions' | 'feedback') => `momeokji.m.${id}.${what}`;

export const defaultConditions: Conditions = {
  budget: 20000,
  days: 3,
  meals_per_day: 2,
  people: 1,
  allergens: [],
  dislikes: [],
  max_cook_min: null,
  staples_at_home: true,
  use_preference: true,
};

// 누구나 쓰는 공개 서버. 웹 화면(momeokji.streamlit.app)과 같은 서버에 앱용 API가 붙어 있다.
export const PUBLIC_SERVER = 'https://momeokji.streamlit.app/~/+/m';

// 공개 주소에서 열면 공개 서버를, 내 PC에서 개발할 때는 PC의 API(8000번)를 찾는다.
export function guessServer(): string {
  if (Platform.OS === 'web') {
    const host = typeof window !== 'undefined' ? window.location.hostname : '';
    return host === 'localhost' || host === '127.0.0.1' ? 'http://localhost:8000' : PUBLIC_SERVER;
  }
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  return host ? `http://${host}:8000` : PUBLIC_SERVER;
}

async function read<T>(key: string, fallback: T): Promise<T> {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}
const write = (key: string, v: unknown) => AsyncStorage.setItem(key, JSON.stringify(v));

let current: Member | null = null;
const newId = (prefix: string) => `${prefix}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

export const store = {
  // ---------------- 회원
  member: () => current,
  listMembers: () => read<Member[]>(K.members, []),

  /** 앱을 열 때 마지막으로 로그인한 회원을 되살린다. 옛 기록이 있으면 회원 하나로 옮긴다. */
  async restore(): Promise<Member | null> {
    const oldFb = await read<FeedbackItem[] | null>(K.oldFeedback, null);
    const oldCond = await read<Conditions | null>(K.oldConditions, null);
    if (oldFb || oldCond) {
      const m: Member = { id: newId('a'), name: '내 기록', kind: 'user' };
      await write(K.members, [...(await this.listMembers()), m]);
      await write(mk(m.id, 'conditions'), { ...defaultConditions, ...(oldCond ?? {}) });
      await write(mk(m.id, 'feedback'), oldFb ?? []);
      await AsyncStorage.multiRemove([K.oldFeedback, K.oldConditions]);
    }
    const saved = await read<Member | null>(K.current, null);
    // 시연 회원과 손님은 앱을 다시 열면 로그인 화면부터 시작한다.
    current = saved && saved.kind === 'user' ? saved : null;
    return current;
  },

  async signUp(name: string, c: Conditions): Promise<Member> {
    const nick = name.trim();
    if (!nick) throw new Error('별명을 넣어 주세요.');
    if (nick.length > 20) throw new Error('별명은 20자까지입니다.');
    const m: Member = { id: newId('a'), name: nick, kind: 'user' };
    await write(K.members, [...(await this.listMembers()), m]);
    await write(mk(m.id, 'conditions'), c);
    await write(mk(m.id, 'feedback'), []);
    return this.logIn(m);
  },

  async logIn(m: Member): Promise<Member> {
    current = m;
    await write(K.current, m);
    return m;
  },

  /** 시연 회원은 로그인할 때마다 서버가 준 처음 조건과 기록으로 되돌린다. */
  async startDemo(d: DemoMember): Promise<Member> {
    const at = new Date(0).toISOString();
    await write(mk(d.id, 'conditions'), { ...defaultConditions, ...d.conditions });
    await write(mk(d.id, 'feedback'), d.feedback.map((f) => ({ ...f, at })));
    return this.logIn({ id: d.id, name: d.name, kind: 'demo', demo_point: d.demo_point });
  },

  async startGuest(): Promise<Member> {
    const m: Member = { id: 'guest', name: '손님', kind: 'guest' };
    await write(mk(m.id, 'conditions'), defaultConditions);
    await write(mk(m.id, 'feedback'), []);
    return this.logIn(m);
  },

  async logOut() {
    if (current && current.kind !== 'user') {
      await AsyncStorage.multiRemove([mk(current.id, 'conditions'), mk(current.id, 'feedback')]);
    }
    current = null;
    await AsyncStorage.removeItem(K.current);
  },

  /** 회원 탈퇴: 회원과 그 회원의 조건, 기록을 이 휴대폰에서 지운다. */
  async deleteMember(id: string) {
    await write(K.members, (await this.listMembers()).filter((m) => m.id !== id));
    await AsyncStorage.multiRemove([mk(id, 'conditions'), mk(id, 'feedback')]);
    if (current?.id === id) await this.logOut();
  },

  // ---------------- 지금 로그인한 회원의 조건과 기록
  loadConditions: () =>
    current ? read<Conditions>(mk(current.id, 'conditions'), defaultConditions) : Promise.resolve(defaultConditions),
  saveConditions: (c: Conditions) => (current ? write(mk(current.id, 'conditions'), c) : Promise.resolve()),
  loadFeedback: () => (current ? read<FeedbackItem[]>(mk(current.id, 'feedback'), []) : Promise.resolve([])),
  async addFeedback(item: Omit<FeedbackItem, 'at'>) {
    if (!current) return [];
    const list = await read<FeedbackItem[]>(mk(current.id, 'feedback'), []);
    list.push({ ...item, at: new Date().toISOString() });
    await write(mk(current.id, 'feedback'), list);
    return list;
  },
  async clearFeedback() {
    if (current) await write(mk(current.id, 'feedback'), []);
  },

  loadServer: () => read<string>(K.server, guessServer()),
  saveServer: (url: string) => write(K.server, url),
};
