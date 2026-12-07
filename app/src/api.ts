import { Platform } from 'react-native';

import type { Alternative, Conditions, DemoMember, FeedbackItem, PhotoResult, PlanResult, ReceiptResult, ShopItem } from './types';

let BASE = 'http://localhost:8000';
export const setBase = (url: string) => {
  BASE = url.replace(/\/+$/, '');
};
export const getBase = () => BASE;

export class ApiError extends Error {}

// 공개 서버는 한동안 아무도 안 쓰면 잠든다. 그때는 JSON 대신 안내 화면이 온다.
const SLEEP_HINT =
  '공개 서버가 잠들어 있는 것 같습니다. https://momeokji.streamlit.app 을 한 번 열어 깨운 뒤(1분쯤 걸립니다) 다시 해 보세요.';
const isPublic = () => BASE.includes('streamlit.app');

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError(isPublic() ? SLEEP_HINT : `서버(${BASE})에 연결하지 못했습니다. 설정에서 주소를 확인하세요.`);
  }
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    /* 본문이 JSON이 아님 */
  }
  if (isPublic() && (body === null || text.trimStart().startsWith('<'))) {
    throw new ApiError(SLEEP_HINT);
  }
  if (!res.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new ApiError(typeof detail === 'string' ? detail : `요청이 실패했습니다(${res.status}).`);
  }
  return body as T;
}

const json = (data: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
});

function planBody(c: Conditions, feedback: FeedbackItem[], extra: Record<string, unknown> = {}) {
  return {
    budget: c.budget,
    days: c.days,
    meals_per_day: c.meals_per_day,
    people: c.people,
    allergens: c.allergens,
    dislikes: c.dislikes,
    max_cook_min: c.max_cook_min,
    staples_at_home: c.staples_at_home,
    feedback: c.use_preference ? feedback.map((f) => ({ menu_id: f.menu_id, label: f.label })) : [],
    ...extra,
  };
}

async function imagePart(uri: string, mimeType?: string | null) {
  // 웹에서는 Blob, 휴대폰에서는 { uri, name, type } 꼴로 보낸다.
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    return blob;
  }
  return { uri, name: 'photo.jpg', type: mimeType || 'image/jpeg' } as unknown as Blob;
}

export const api = {
  health: () => call<{ ok: boolean; ai: boolean; menus: number; price_source: string; price_date: string }>('/api/health'),
  members: () => call<{ members: DemoMember[] }>('/api/members'),
  options: () =>
    call<{ allergens: string[]; ingredients: string[]; staples: string[]; notice: string }>('/api/options'),
  plan: (c: Conditions, fb: FeedbackItem[]) => call<PlanResult>('/api/plan', json(planBody(c, fb))),
  evaluate: (c: Conditions, plan: string[]) => call<PlanResult>('/api/evaluate', json(planBody(c, [], { plan }))),
  alternatives: (c: Conditions, plan: string[], slot: number) =>
    call<Alternative[]>(`/api/alternatives?slot=${slot}`, json(planBody(c, [], { plan }))),
  recipe: (menu_id: string, people: number) =>
    call<{ steps: string[]; tips: string[] }>('/api/recipe', json({ menu_id, people })),
  preference: (fb: FeedbackItem[]) =>
    call<{ n_records: number; trained: boolean; accuracy: number | null; baseline: number | null; message: string }>(
      '/api/preference',
      json(fb.map((f) => ({ menu_id: f.menu_id, label: f.label }))),
    ),
  async receipt(uri: string, mimeType: string | null | undefined, shopping: ShopItem[]) {
    const form = new FormData();
    form.append('image', await imagePart(uri, mimeType));
    form.append('shopping', JSON.stringify(shopping));
    return call<ReceiptResult>('/api/receipt', { method: 'POST', body: form });
  },
  async photo(uri: string, mimeType: string | null | undefined, c: Conditions) {
    const form = new FormData();
    form.append('image', await imagePart(uri, mimeType));
    form.append('allergens', JSON.stringify(c.allergens));
    form.append('dislikes', JSON.stringify(c.dislikes));
    return call<PhotoResult>('/api/photo-ingredients', { method: 'POST', body: form });
  },
};
