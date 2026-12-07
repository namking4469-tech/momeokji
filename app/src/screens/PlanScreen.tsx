import { useState } from 'react';
import { Modal, Pressable, ScrollView, Switch, Text, TextInput, View } from 'react-native';

import { api, ApiError } from '../api';
import { store } from '../store';
import { color, won } from '../theme';
import type { Alternative, Conditions, FeedbackItem, PlanResult, Slot } from '../types';
import { Button, Card, Chip, Label, Muted, Notice, Segmented, Stepper, Title, s } from '../ui';

type Props = {
  cond: Conditions;
  setCond: (c: Conditions) => void;
  result: PlanResult | null;
  setResult: (r: PlanResult | null) => void;
  feedback: FeedbackItem[];
  setFeedback: (f: FeedbackItem[]) => void;
  allergens: string[];
  ingredients: string[];
  ai: boolean;
};

export default function PlanScreen(p: Props) {
  const { cond, setCond, result } = p;
  const [open, setOpen] = useState(!result);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [swap, setSwap] = useState<{ slot: Slot; alts: Alternative[] } | null>(null);
  const [recipe, setRecipe] = useState<{ title: string; steps: string[]; tips: string[] } | null>(null);
  const [recipeBusy, setRecipeBusy] = useState<string | null>(null);
  const [showDislikes, setShowDislikes] = useState(false);

  const update = (patch: Partial<Conditions>) => {
    const next = { ...cond, ...patch };
    setCond(next);
    store.saveConditions(next);
  };
  const toggle = (key: 'allergens' | 'dislikes', v: string) =>
    update({ [key]: cond[key].includes(v) ? cond[key].filter((x) => x !== v) : [...cond[key], v] });

  async function makePlan() {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.plan(cond, p.feedback);
      if (!r.ok) setErr(r.error ?? '식단을 만들지 못했습니다.');
      else {
        p.setResult(r);
        setOpen(false);
      }
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function rate(slot: Slot, label: 0 | 1) {
    p.setFeedback(await store.addFeedback({ menu_id: slot.메뉴ID, menu: slot.메뉴, label }));
  }

  async function openSwap(slot: Slot) {
    if (!result) return;
    try {
      const alts = await api.alternatives(cond, result.plan, slot.칸);
      setSwap({ slot, alts });
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    }
  }

  async function applySwap(menuId: string) {
    if (!result || !swap) return;
    const plan = [...result.plan];
    plan[swap.slot.칸] = menuId;
    try {
      const r = await api.evaluate(cond, plan);
      p.setFeedback(await store.addFeedback({ menu_id: swap.slot.메뉴ID, menu: swap.slot.메뉴, label: 0 }));
      p.setResult(r);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    }
    setSwap(null);
  }

  async function showRecipe(slot: Slot) {
    setRecipeBusy(slot.메뉴ID);
    try {
      const r = await api.recipe(slot.메뉴ID, cond.people);
      setRecipe({ title: slot.메뉴, ...r });
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setRecipeBusy(null);
    }
  }

  const days = result ? Array.from(new Set(result.slots.map((x) => x.일차))) : [];

  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
      <Card>
        <Pressable onPress={() => setOpen(!open)} style={[s.row, { justifyContent: 'space-between' }]}>
          <Title>조건</Title>
          <Text style={{ color: color.gray }}>
            {won(cond.budget)} · {cond.days}일 · 하루 {cond.meals_per_day}끼 · {cond.people}명 {open ? '▲' : '▼'}
          </Text>
        </Pressable>
        {open && (
          <View>
            <Label>예산</Label>
            <View style={[s.row, { gap: 8 }]}>
              <TextInput
                accessibilityLabel="예산"
                keyboardType="number-pad"
                value={String(cond.budget)}
                onChangeText={(t) => update({ budget: Number(t.replace(/[^0-9]/g, '')) || 0 })}
                style={{ flex: 1, backgroundColor: color.mint, borderRadius: 12, padding: 10, fontSize: 16, fontWeight: '700' }}
              />
              <Text style={{ fontSize: 16 }}>원</Text>
            </View>
            <Label>기간</Label>
            <Stepper value={cond.days} min={1} max={7} unit="일" onChange={(v) => update({ days: v })} />
            <Label>하루 끼니</Label>
            <Segmented
              items={[1, 2, 3].map((n) => ({ label: `${n}끼`, value: n }))}
              value={cond.meals_per_day}
              onChange={(v) => update({ meals_per_day: v })}
            />
            <Label>인원</Label>
            <Stepper value={cond.people} min={1} max={6} unit="명" onChange={(v) => update({ people: v })} />
            <Label>조리 시간</Label>
            <Segmented<number | null>
              items={[
                { label: '제한 없음', value: null },
                { label: '15분', value: 15 },
                { label: '20분', value: 20 },
                { label: '30분', value: 30 },
              ]}
              value={cond.max_cook_min}
              onChange={(v) => update({ max_cook_min: v })}
            />
            <Label>알레르기 (무조건 뺍니다)</Label>
            <View style={s.wrap}>
              {p.allergens.map((a) => (
                <Chip key={a} label={a} warn on={cond.allergens.includes(a)} onPress={() => toggle('allergens', a)} />
              ))}
            </View>
            <Pressable onPress={() => setShowDislikes(!showDislikes)}>
              <Label>
                싫어하는 재료 {cond.dislikes.length ? `(${cond.dislikes.join(', ')})` : ''} {showDislikes ? '▲' : '▼'}
              </Label>
            </Pressable>
            {showDislikes && (
              <View style={s.wrap}>
                {p.ingredients.map((a) => (
                  <Chip key={a} label={a} on={cond.dislikes.includes(a)} onPress={() => toggle('dislikes', a)} />
                ))}
              </View>
            )}
            <View style={[s.row, { justifyContent: 'space-between', marginTop: 12 }]}>
              <Text style={{ flex: 1 }}>쌀과 기본 양념은 집에 있음</Text>
              <Switch value={cond.staples_at_home} onValueChange={(v) => update({ staples_at_home: v })} />
            </View>
            <View style={[s.row, { justifyContent: 'space-between', marginTop: 8 }]}>
              <Text style={{ flex: 1 }}>내 기록으로 학습한 선호 반영 ({p.feedback.length}건)</Text>
              <Switch value={cond.use_preference} onValueChange={(v) => update({ use_preference: v })} />
            </View>
          </View>
        )}
        <View style={{ marginTop: 14 }}>
          <Button title={result ? '다시 짜기' : '식단 짜기'} onPress={makePlan} busy={busy} />
        </View>
      </Card>

      {err && <Notice tone="warn" text={err} />}

      {result && (
        <>
          <Card style={{ backgroundColor: result.over_budget ? color.redLight : color.leafLight }}>
            <Text style={{ fontSize: 13, color: color.gray }}>장보기 금액</Text>
            <Text style={{ fontSize: 30, fontWeight: '800', color: color.green }}>{won(result.total)}</Text>
            <Text style={{ marginTop: 4 }}>{result.budget_message}</Text>
            <Text style={{ marginTop: 8, fontSize: 13, color: color.gray }}>
              레시피 사용량만 더하면 {won(result.usage_total)}. 파는 단위로 사야 해서 실제로는 더 듭니다.
            </Text>
          </Card>
          {result.warnings.map((w) => (
            <Notice key={w} tone="warn" text={w} />
          ))}
          {days.map((d) => (
            <View key={d}>
              <Text style={{ fontSize: 16, fontWeight: '800', color: color.green, marginVertical: 6 }}>{d}일째</Text>
              {result.slots
                .filter((x) => x.일차 === d)
                .map((slot) => (
                  <Card key={slot.칸}>
                    <Text style={{ fontSize: 12, color: color.gray }}>
                      {slot.끼니} · {slot.갈래} · {slot.조리분}분
                    </Text>
                    <Text style={{ fontSize: 18, fontWeight: '800', color: color.ink, marginVertical: 4 }}>{slot.메뉴}</Text>
                    <View style={s.wrap}>
                      {(slot.주재료 ?? []).map((i) => (
                        <View key={i} style={{ backgroundColor: color.leafLight, borderRadius: 8, paddingHorizontal: 7, paddingVertical: 2, marginRight: 4 }}>
                          <Text style={{ fontSize: 12 }}>{i}</Text>
                        </View>
                      ))}
                    </View>
                    <View style={[s.row, { gap: 6, marginTop: 10 }]}>
                      <View style={{ flex: 1 }}><Button small kind="ghost" title="좋아요" onPress={() => rate(slot, 1)} /></View>
                      <View style={{ flex: 1 }}><Button small kind="ghost" title="별로예요" onPress={() => rate(slot, 0)} /></View>
                      <View style={{ flex: 1 }}><Button small kind="ghost" title="바꾸기" onPress={() => openSwap(slot)} /></View>
                      {(p.ai || slot.메뉴ID.startsWith('r')) && (
                        <View style={{ flex: 1 }}>
                          <Button small kind="ghost" title="만드는 법" busy={recipeBusy === slot.메뉴ID} onPress={() => showRecipe(slot)} />
                        </View>
                      )}
                    </View>
                  </Card>
                ))}
            </View>
          ))}
          <Muted>{result.notice}</Muted>
          <Muted>가격: {result.price_source}, {result.price_date} 기준</Muted>
        </>
      )}

      <Modal visible={!!swap} transparent animationType="slide" onRequestClose={() => setSwap(null)}>
        <View style={{ flex: 1, backgroundColor: '#0006', justifyContent: 'flex-end' }}>
          <View style={{ backgroundColor: color.cream, padding: 16, borderTopLeftRadius: 20, borderTopRightRadius: 20 }}>
            <Title>{swap?.slot.메뉴} 대신</Title>
            <Muted>재료가 겹치는 메뉴부터 보여 줍니다. 알레르기와 싫어하는 재료는 그대로 뺍니다.</Muted>
            <View style={{ height: 10 }} />
            {swap?.alts.length === 0 && <Text>바꿀 수 있는 메뉴가 없습니다.</Text>}
            {swap?.alts.map((a) => (
              <Pressable key={a.메뉴ID} onPress={() => applySwap(a.메뉴ID)} style={{ paddingVertical: 12, borderBottomWidth: 1, borderColor: color.line }}>
                <Text style={{ fontSize: 16, fontWeight: '700' }}>{a.메뉴}</Text>
                <Text style={{ color: color.gray, fontSize: 12 }}>겹치는 재료: {a.겹치는재료.join(', ') || '없음'}</Text>
              </Pressable>
            ))}
            <View style={{ height: 12 }} />
            <Button kind="ghost" title="닫기" onPress={() => setSwap(null)} />
          </View>
        </View>
      </Modal>

      <Modal visible={!!recipe} transparent animationType="fade" onRequestClose={() => setRecipe(null)}>
        <View style={{ flex: 1, backgroundColor: '#0006', justifyContent: 'center', padding: 20 }}>
          <View style={{ backgroundColor: color.cream, padding: 16, borderRadius: 20, maxHeight: '85%' }}>
            <ScrollView>
              <Title>{recipe?.title}</Title>
              {recipe?.steps.map((st, i) => (
                <Text key={i} style={{ marginBottom: 8, lineHeight: 21 }}>
                  {i + 1}. {st}
                </Text>
              ))}
              {recipe?.tips.map((t) => (
                <Muted key={t}>· {t}</Muted>
              ))}
            </ScrollView>
            <View style={{ height: 12 }} />
            <Button kind="ghost" title="닫기" onPress={() => setRecipe(null)} />
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}
