// 조건과 기록은 이 휴대폰 안(AsyncStorage)에만 저장한다. 서버에는 남기지 않는다.
import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import { Platform } from 'react-native';

import type { Conditions, FeedbackItem } from './types';

const K = { conditions: 'momeokji.conditions', feedback: 'momeokji.feedback', server: 'momeokji.server' };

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

export const store = {
  loadConditions: () => read<Conditions>(K.conditions, defaultConditions),
  saveConditions: (c: Conditions) => AsyncStorage.setItem(K.conditions, JSON.stringify(c)),
  loadFeedback: () => read<FeedbackItem[]>(K.feedback, []),
  async addFeedback(item: Omit<FeedbackItem, 'at'>) {
    const list = await read<FeedbackItem[]>(K.feedback, []);
    list.push({ ...item, at: new Date().toISOString() });
    await AsyncStorage.setItem(K.feedback, JSON.stringify(list));
    return list;
  },
  loadServer: () => read<string>(K.server, guessServer()),
  saveServer: (url: string) => AsyncStorage.setItem(K.server, JSON.stringify(url)),
  async clearAll() {
    await AsyncStorage.multiRemove([K.conditions, K.feedback]);
  },
};
