import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { color, won } from '../theme';
import type { PlanResult } from '../types';
import { Card, Muted, Notice, Title, s } from '../ui';

export default function ShopScreen({ result }: { result: PlanResult | null }) {
  const [done, setDone] = useState<Record<string, boolean>>({});
  if (!result) {
    return (
      <View style={{ padding: 16 }}>
        <Notice text="식단을 먼저 짜 주세요. 식단의 재료를 파는 단위로 묶어 여기에 보여 줍니다." />
      </View>
    );
  }
  const buy = result.shopping.filter((x) => !x.집에있음);
  const home = result.shopping.filter((x) => x.집에있음);
  const left = buy.filter((x) => !done[x.재료]).reduce((a, x) => a + x.금액, 0);

  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
      <Card>
        <Title>사야 할 것 {buy.length}가지</Title>
        <Text style={{ fontSize: 26, fontWeight: '800', color: color.green }}>{won(result.total)}</Text>
        <Muted>아직 안 담은 것 {won(left)}. 누르면 담은 것으로 표시됩니다.</Muted>
      </Card>
      {buy.map((it) => {
        const on = !!done[it.재료];
        return (
          <Pressable
            key={it.재료}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: on }}
            onPress={() => setDone({ ...done, [it.재료]: !on })}
            style={[s.row, { backgroundColor: color.white, borderRadius: 12, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: on ? color.leaf : color.line }]}
          >
            <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: color.green, backgroundColor: on ? color.green : 'transparent', marginRight: 12, alignItems: 'center', justifyContent: 'center' }}>
              {on && <Text style={{ color: color.white, fontWeight: '800' }}>✓</Text>}
            </View>
            <View style={{ flex: 1 }}>
              <Text style={{ fontSize: 16, fontWeight: '700', textDecorationLine: on ? 'line-through' : 'none' }}>
                {it.재료} {it.살개수} × {it.판매단위}
              </Text>
              <Text style={{ fontSize: 12, color: color.gray }}>
                {it.필요g.toLocaleString('ko-KR')}g 쓰고 {it.남는g.toLocaleString('ko-KR')}g 남음{it.평년보다쌈 ? ' · 평년보다 쌈' : ''}
              </Text>
            </View>
            <Text style={{ fontWeight: '700' }}>{won(it.금액)}</Text>
          </Pressable>
        );
      })}
      {home.length > 0 && (
        <Muted>집에 있다고 본 것: {home.map((h) => `${h.재료} ${h.필요g}g`).join(', ')}</Muted>
      )}
      {result.leftovers.length > 0 && (
        <Card style={{ marginTop: 12 }}>
          <Title>남는 재료</Title>
          {result.leftovers.map((l) => (
            <Text key={l.재료}>
              {l.재료} {l.남는g}g ({won(l.버릴수있는금액)})
            </Text>
          ))}
          {result.leftover_menus.length > 0 && (
            <Text style={{ marginTop: 8 }}>
              다음에 {result.leftover_menus.map((m) => m.메뉴).join(', ')}을(를) 하면 남는 재료를 씁니다.
            </Text>
          )}
        </Card>
      )}
    </ScrollView>
  );
}
