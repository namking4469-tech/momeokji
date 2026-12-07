import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useState } from 'react';
import { Image, Platform, Pressable, SafeAreaView, StyleSheet, Text, View } from 'react-native';

import { api, ApiError, setBase } from './src/api';
import MeScreen from './src/screens/MeScreen';
import PhotoScreen from './src/screens/PhotoScreen';
import PlanScreen from './src/screens/PlanScreen';
import ShopScreen from './src/screens/ShopScreen';
import { defaultConditions, store } from './src/store';
import { color } from './src/theme';
import type { Conditions, FeedbackItem, PlanResult } from './src/types';

const TABS = [
  { key: 'plan', label: '식단' },
  { key: 'shop', label: '장보기' },
  { key: 'photo', label: '사진' },
  { key: 'me', label: '내 기록' },
] as const;
type TabKey = (typeof TABS)[number]['key'];

export default function App() {
  const [tab, setTab] = useState<TabKey>('plan');
  const [cond, setCond] = useState<Conditions>(defaultConditions);
  const [result, setResult] = useState<PlanResult | null>(null);
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [server, setServer] = useState('');
  const [allergens, setAllergens] = useState<string[]>([]);
  const [ingredients, setIngredients] = useState<string[]>([]);
  const [ai, setAi] = useState(false);
  const [status, setStatus] = useState('연결 중');

  const connect = useCallback(async () => {
    setStatus('연결 중');
    try {
      const h = await api.health();
      const o = await api.options();
      setAllergens(o.allergens);
      setIngredients(o.ingredients);
      setAi(h.ai);
      setStatus(`연결됨 · 메뉴 ${h.menus}개 · AI ${h.ai ? '켜짐' : '꺼짐(키 없음)'}`);
    } catch (e) {
      setStatus(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    (async () => {
      const url = await store.loadServer();
      setBase(url);
      setServer(url);
      setCond({ ...defaultConditions, ...(await store.loadConditions()) });
      setFeedback(await store.loadFeedback());
      await connect();
    })();
  }, [connect]);

  return (
    <SafeAreaView style={st.root}>
      <StatusBar style="dark" />
      <View style={st.header}>
        <Image source={require('./assets/icon.png')} style={st.logo} />
        <View style={{ flex: 1 }}>
          <Text style={st.brand}>모먹지?</Text>
          <Text style={st.sub}>예산 안에서 식단과 장보기 목록을</Text>
        </View>
      </View>
      {status.startsWith('연결됨') ? null : (
        <Pressable onPress={() => setTab('me')} style={st.banner}>
          <Text style={{ color: color.ink }}>{status}</Text>
        </Pressable>
      )}
      <View style={{ flex: 1 }}>
        {tab === 'plan' && (
          <PlanScreen
            cond={cond}
            setCond={setCond}
            result={result}
            setResult={setResult}
            feedback={feedback}
            setFeedback={setFeedback}
            allergens={allergens}
            ingredients={ingredients}
            ai={ai}
          />
        )}
        {tab === 'shop' && <ShopScreen result={result} />}
        {tab === 'photo' && <PhotoScreen result={result} cond={cond} ai={ai} />}
        {tab === 'me' && (
          <MeScreen server={server} setServer={setServer} feedback={feedback} setFeedback={setFeedback} onReconnect={connect} status={status} />
        )}
      </View>
      <View style={st.tabbar} accessibilityRole="tablist">
        {TABS.map((t) => (
          <Pressable
            key={t.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: tab === t.key }}
            onPress={() => setTab(t.key)}
            style={[st.tab, tab === t.key && st.tabOn]}
          >
            <Text style={[st.tabText, tab === t.key && { color: color.white, fontWeight: '800' }]}>{t.label}</Text>
          </Pressable>
        ))}
      </View>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  root: { flex: 1, backgroundColor: color.cream, paddingTop: Platform.OS === 'android' ? 32 : 0 },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 10, gap: 10 },
  logo: { width: 44, height: 44, borderRadius: 10 },
  brand: { fontSize: 22, fontWeight: '900', color: color.green },
  sub: { fontSize: 12, color: color.gray },
  banner: { backgroundColor: color.redLight, marginHorizontal: 16, padding: 10, borderRadius: 10 },
  tabbar: { flexDirection: 'row', backgroundColor: color.mint, padding: 6, gap: 6, borderTopWidth: 1, borderColor: color.line },
  tab: { flex: 1, paddingVertical: 12, borderRadius: 12, alignItems: 'center' },
  tabOn: { backgroundColor: color.green },
  tabText: { color: color.green, fontSize: 15 },
});
