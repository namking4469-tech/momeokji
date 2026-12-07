import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useState } from 'react';
import { Image, Platform, Pressable, SafeAreaView, StyleSheet, Text, View } from 'react-native';

import { api, ApiError, setBase } from './src/api';
import LoginScreen from './src/screens/LoginScreen';
import MeScreen from './src/screens/MeScreen';
import PhotoScreen from './src/screens/PhotoScreen';
import PlanScreen from './src/screens/PlanScreen';
import ShopScreen from './src/screens/ShopScreen';
import { defaultConditions, store } from './src/store';
import { color } from './src/theme';
import type { Conditions, FeedbackItem, Member, PlanResult } from './src/types';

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
  const [member, setMember] = useState<Member | null>(null);
  const [ready, setReady] = useState(false);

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
      const m = await store.restore();
      if (m) await enter(m);
      setReady(true);
      await connect();
    })();
  }, [connect]);

  async function enter(m: Member) {
    setMember(m);
    setCond({ ...defaultConditions, ...(await store.loadConditions()) });
    setFeedback(await store.loadFeedback());
    setResult(null);
    setTab('plan');
  }

  async function leave() {
    await store.logOut();
    setMember(null);
    setResult(null);
    setFeedback([]);
    setCond(defaultConditions);
  }

  return (
    <SafeAreaView style={st.root}>
      <StatusBar style="dark" />
      <View style={st.header}>
        <Image source={require('./assets/icon.png')} style={st.logo} />
        <View style={{ flex: 1 }}>
          <Text style={st.brand}>모먹지?</Text>
          <Text style={st.sub}>예산 안에서 식단과 장보기 목록을</Text>
        </View>
        {member && (
          <Pressable accessibilityRole="button" onPress={leave} style={st.who}>
            <Text style={st.whoName} numberOfLines={1}>
              {member.name}
              {member.kind === 'demo' ? ' (시연)' : member.kind === 'guest' ? '' : ' 님'}
            </Text>
            <Text style={st.whoOut}>로그아웃</Text>
          </Pressable>
        )}
      </View>
      {status.startsWith('연결됨') ? null : (
        <Pressable onPress={() => setTab('me')} style={st.banner}>
          <Text style={{ color: color.ink }}>{status}</Text>
        </Pressable>
      )}
      {member?.kind === 'demo' && tab === 'plan' && member.demo_point ? (
        <View style={st.demo}>
          <Text style={{ color: color.ink, lineHeight: 19, fontSize: 13 }}>
            <Text style={{ fontWeight: '800' }}>시연 회원 {member.name} · </Text>
            {member.demo_point}
          </Text>
        </View>
      ) : null}
      {!member ? (
        <View style={{ flex: 1 }}>{ready && <LoginScreen onLogin={enter} connected={status.startsWith('연결됨')} />}</View>
      ) : (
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
          <MeScreen
            member={member}
            server={server}
            setServer={setServer}
            feedback={feedback}
            setFeedback={setFeedback}
            onReconnect={connect}
            onReset={enter}
            onLeave={leave}
            status={status}
          />
        )}
      </View>
      )}
      {member && (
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
      )}
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  root: { flex: 1, backgroundColor: color.cream, paddingTop: Platform.OS === 'android' ? 32 : 0 },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 10, gap: 10 },
  logo: { width: 44, height: 44, borderRadius: 10 },
  brand: { fontSize: 22, fontWeight: '900', color: color.green },
  sub: { fontSize: 12, color: color.gray },
  who: { alignItems: 'flex-end', maxWidth: 140 },
  whoName: { fontSize: 14, fontWeight: '800', color: color.green },
  whoOut: { fontSize: 12, color: color.gray, textDecorationLine: 'underline' },
  demo: { backgroundColor: color.leafLight, marginHorizontal: 16, marginBottom: 4, padding: 10, borderRadius: 10 },
  banner: { backgroundColor: color.redLight, marginHorizontal: 16, padding: 10, borderRadius: 10 },
  tabbar: { flexDirection: 'row', backgroundColor: color.mint, padding: 6, gap: 6, borderTopWidth: 1, borderColor: color.line },
  tab: { flex: 1, paddingVertical: 12, borderRadius: 12, alignItems: 'center' },
  tabOn: { backgroundColor: color.green },
  tabText: { color: color.green, fontSize: 15 },
});
