import { useCallback, useEffect, useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';

import { api, ApiError } from '../api';
import { defaultConditions, store } from '../store';
import { color, won } from '../theme';
import type { Conditions, DemoMember, Member } from '../types';
import { Button, Card, Label, Muted, Notice, Segmented, Stepper, Title, s } from '../ui';

type Props = {
  onLogin: (m: Member) => void;
  connected: boolean;
};

function summary(c: Conditions) {
  const parts = [won(c.budget), `${c.days}일`, `하루 ${c.meals_per_day}끼`, `${c.people}명`];
  if (c.allergens.length) parts.push(`알레르기 ${c.allergens.join('·')}`);
  if (c.dislikes.length) parts.push(`싫어하는 재료 ${c.dislikes.join('·')}`);
  if (c.max_cook_min) parts.push(`${c.max_cook_min}분 안`);
  if (!c.staples_at_home) parts.push('양념도 삼');
  return parts.join(', ');
}

export default function LoginScreen(p: Props) {
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [demos, setDemos] = useState<DemoMember[]>([]);
  const [mine, setMine] = useState<Member[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [cond, setCond] = useState<Conditions>(defaultConditions);

  const load = useCallback(async () => {
    setMine(await store.listMembers());
    try {
      setDemos((await api.members()).members);
      setErr(null);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, p.connected]);

  async function signUp() {
    try {
      p.onLogin(await store.signUp(name, cond));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
      <Segmented
        items={[
          { label: '로그인', value: 'login' as const },
          { label: '회원가입', value: 'signup' as const },
        ]}
        value={mode}
        onChange={setMode}
      />
      <View style={{ height: 12 }} />
      {err && <Notice tone="warn" text={err} />}

      {mode === 'login' ? (
        <>
          <Title>시연 회원으로 들어가기</Title>
          <Muted>지어낸 회원 여섯 명입니다. 한 사람이 기능 하나씩을 보여 주도록 조건을 다르게 잡았습니다. 다시 로그인하면 처음 상태로 돌아갑니다.</Muted>
          <View style={{ height: 8 }} />
          {demos.map((d) => (
            <Card key={d.id}>
              <View style={[s.row, { gap: 6, alignItems: 'center' }]}>
                <Text style={{ fontSize: 18, fontWeight: '800', color: color.ink }}>{d.name}</Text>
                <View style={{ backgroundColor: color.leafLight, borderRadius: 8, paddingHorizontal: 7, paddingVertical: 2 }}>
                  <Text style={{ fontSize: 12 }}>가상 회원</Text>
                </View>
              </View>
              <Text style={{ marginTop: 4, lineHeight: 20 }}>{d.intro}</Text>
              <Muted>
                조건: {summary(d.conditions)}
                {d.records ? ` · 기록 ${d.records}건` : ''}
              </Muted>
              <Muted>보여 줄 것: {d.demo_point}</Muted>
              <View style={{ marginTop: 8 }}>
                <Button title="이 회원으로 로그인" onPress={async () => p.onLogin(await store.startDemo(d))} />
              </View>
            </Card>
          ))}

          <Title>이 휴대폰에서 만든 회원</Title>
          {mine.length === 0 && <Muted>아직 없습니다. 위의 '회원가입'에서 만들 수 있습니다.</Muted>}
          {mine.map((m) => (
            <Card key={m.id}>
              <View style={[s.row, { justifyContent: 'space-between', alignItems: 'center' }]}>
                <Text style={{ fontSize: 16, fontWeight: '700' }}>{m.name}</Text>
                <Button small title="로그인" onPress={async () => p.onLogin(await store.logIn(m))} />
              </View>
            </Card>
          ))}
          <View style={{ marginTop: 8 }}>
            <Button kind="ghost" title="회원 없이 둘러보기" onPress={async () => p.onLogin(await store.startGuest())} />
          </View>
          <Muted>손님으로 들어가면 기본 조건으로 시작하고, 로그아웃하면 기록이 사라집니다.</Muted>
        </>
      ) : (
        <Card>
          <Title>회원가입</Title>
          <Text style={{ lineHeight: 20 }}>별명과 평소 조건만 받습니다. 비밀번호, 이메일, 전화번호는 받지 않습니다.</Text>
          <Muted>회원과 기록은 이 휴대폰 안에만 저장되고 서버에는 보내지 않습니다.</Muted>
          <Label>별명</Label>
          <TextInput
            accessibilityLabel="별명"
            value={name}
            onChangeText={setName}
            maxLength={20}
            placeholder="예: 자취 3년차"
            style={{ backgroundColor: color.mint, borderRadius: 12, padding: 10, fontSize: 16 }}
          />
          <Label>예산</Label>
          <Stepper value={cond.budget} min={0} max={300000} step={1000} unit="원" onChange={(v) => setCond({ ...cond, budget: v })} />
          <Label>기간</Label>
          <Stepper value={cond.days} min={1} max={7} unit="일" onChange={(v) => setCond({ ...cond, days: v })} />
          <Label>하루 끼니</Label>
          <Segmented
            items={[1, 2, 3].map((n) => ({ label: `${n}끼`, value: n }))}
            value={cond.meals_per_day}
            onChange={(v) => setCond({ ...cond, meals_per_day: v })}
          />
          <Label>인원</Label>
          <Stepper value={cond.people} min={1} max={6} unit="명" onChange={(v) => setCond({ ...cond, people: v })} />
          <Muted>알레르기와 싫어하는 재료는 가입한 뒤 식단 화면의 조건에서 고를 수 있습니다.</Muted>
          <View style={{ marginTop: 12 }}>
            <Button title="가입하고 시작하기" onPress={signUp} disabled={!name.trim()} />
          </View>
        </Card>
      )}
    </ScrollView>
  );
}
