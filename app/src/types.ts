export type Slot = {
  칸: number;
  일차: number;
  끼니: string;
  메뉴ID: string;
  메뉴: string;
  갈래: string;
  조리분: number;
  주재료: string[] | null;
};

export type ShopItem = {
  재료: string;
  분류: string;
  판매단위: string;
  살개수: number;
  금액: number;
  필요g: number;
  남는g: number;
  집에있음: boolean;
  평년보다쌈: boolean;
};

export type PlanResult = {
  ok: boolean;
  error?: string;
  plan: string[];
  slots: Slot[];
  shopping: ShopItem[];
  total: number;
  usage_total: number;
  waste_value: number;
  budget: number;
  over_budget: boolean;
  min_needed: number;
  budget_message: string;
  nutrition_avg: Record<string, number>;
  nutrition_ref_pct: Record<string, number>;
  leftovers: { 재료: string; 남는g: number; 버릴수있는금액: number }[];
  leftover_menus: { 메뉴: string; 쓰는재료: string[] }[];
  warnings: string[];
  notice: string;
  price_source: string;
  price_date: string;
  preference: { message: string; used: boolean } | null;
};

export type Conditions = {
  budget: number;
  days: number;
  meals_per_day: number;
  people: number;
  allergens: string[];
  dislikes: string[];
  max_cook_min: number | null;
  staples_at_home: boolean;
  use_preference: boolean;
};

export type FeedbackItem = { menu_id: string; menu: string; label: 0 | 1; at: string };

// demo: 서버가 내주는 지어낸 시연 회원, user: 이 기기에서 가입한 회원, guest: 회원 없이 둘러보는 손님
export type MemberKind = 'demo' | 'user' | 'guest';
export type Member = { id: string; name: string; kind: MemberKind; demo_point?: string };

export type DemoMember = {
  id: string;
  name: string;
  intro: string;
  demo_point: string;
  conditions: Conditions;
  records: number;
  feedback: { menu_id: string; menu: string; label: 0 | 1 }[];
};

export type Alternative = { 메뉴ID: string; 메뉴: string; 유사도: number; 겹치는재료: string[] };

export type ReceiptResult = {
  receipt: { readable: boolean; store: string; date: string; total: number; note: string; items: { name: string; price: number }[] };
  comparison: null | {
    verdict: string;
    within_tolerance: boolean;
    gap: number | null;
    expected_sum: number;
    actual_sum: number;
    table: { 재료: string; 예상금액: number; 실제금액: number; 산것: boolean }[];
    unmatched: { 영수증품목: string; 금액: number }[];
  };
};

export type PhotoResult = {
  found: { items: { name: string; confidence: string }[]; others: string[]; note: string };
  menus: { 메뉴ID: string; 메뉴: string; 쓰는재료: string[]; 활용비율: number }[];
};
