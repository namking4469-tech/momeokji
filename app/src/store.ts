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

// 개발 중에는 Expo 서버가 돌아가는 PC의 주소에서 API(8000번)를 찾는다.
export function guessServer(): string {
  if (Platform.OS === 'web') return 'http://localhost:8000';
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  return host ? `http://${host}:8000` : 'http://192.168.0.2:8000';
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
