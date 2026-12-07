import * as ImagePicker from 'expo-image-picker';
import { useState } from 'react';
import { Image, Platform, ScrollView, Text, View } from 'react-native';

import { api, ApiError } from '../api';
import { color, won } from '../theme';
import type { Conditions, PhotoResult, PlanResult, ReceiptResult } from '../types';
import { Button, Card, Muted, Notice, Title, s } from '../ui';

type Picked = { uri: string; mimeType?: string | null };

async function pick(camera: boolean): Promise<Picked | null> {
  if (camera && Platform.OS !== 'web') {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return null;
  }
  const opts: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 0.7 };
  const r = camera && Platform.OS !== 'web' ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
  if (r.canceled || !r.assets?.length) return null;
  return { uri: r.assets[0].uri, mimeType: r.assets[0].mimeType };
}

export default function PhotoScreen({ result, cond, ai }: { result: PlanResult | null; cond: Conditions; ai: boolean }) {
  const [receiptImg, setReceiptImg] = useState<Picked | null>(null);
  const [receipt, setReceipt] = useState<ReceiptResult | null>(null);
  const [fridgeImg, setFridgeImg] = useState<Picked | null>(null);
  const [found, setFound] = useState<PhotoResult | null>(null);
  const [busy, setBusy] = useState<'receipt' | 'fridge' | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function checkReceipt() {
    if (!receiptImg || !result) return;
    setBusy('receipt');
    setErr(null);
    try {
      setReceipt(await api.receipt(receiptImg.uri, receiptImg.mimeType, result.shopping));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  async function findMenus() {
    if (!fridgeImg) return;
    setBusy('fridge');
    setErr(null);
    try {
      setFound(await api.photo(fridgeImg.uri, fridgeImg.mimeType, cond));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  const cmp = receipt?.comparison;

  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
      {!ai && <Notice tone="warn" text="서버에 Claude API 키가 없어 사진 기능이 꺼져 있습니다. 서버 PC의 .env 에 ANTHROPIC_API_KEY 를 넣어 주세요." />}
      {err && <Notice tone="warn" text={err} />}

      <Card>
        <Title>영수증으로 확인</Title>
        <Muted>목록대로 장을 보고 영수증을 찍으면, 예상 금액과 실제 금액이 얼마나 다른지 봅니다. 10% 안이면 성공입니다.</Muted>
        {!result && <Notice text="견줄 장보기 목록이 없습니다. 식단을 먼저 짜 주세요." />}
        {receiptImg && <Image source={{ uri: receiptImg.uri }} style={{ width: '100%', height: 220, borderRadius: 12, marginTop: 10 }} resizeMode="contain" />}
        <View style={[s.row, { gap: 8, marginTop: 10 }]}>
          <View style={{ flex: 1 }}><Button kind="ghost" title="사진 찍기" onPress={async () => setReceiptImg((await pick(true)) ?? receiptImg)} /></View>
          <View style={{ flex: 1 }}><Button kind="ghost" title="앨범에서" onPress={async () => setReceiptImg((await pick(false)) ?? receiptImg)} /></View>
        </View>
        <View style={{ marginTop: 8 }}>
          <Button title="영수증 읽기" onPress={checkReceipt} disabled={!receiptImg || !result || !ai} busy={busy === 'receipt'} />
        </View>
        {receipt && !cmp && <Notice tone="warn" text={`영수증을 읽지 못했습니다. ${receipt.receipt.note}`} />}
        {cmp && (
          <View style={{ marginTop: 12 }}>
            <Notice tone={cmp.within_tolerance ? 'ok' : 'warn'} text={cmp.verdict} />
            {cmp.table.filter((r) => r.산것).map((r) => (
              <View key={r.재료} style={[s.row, { justifyContent: 'space-between', paddingVertical: 4 }]}>
                <Text>{r.재료}</Text>
                <Text>
                  예상 {won(r.예상금액)} / 실제 {won(r.실제금액)}
                </Text>
              </View>
            ))}
            {cmp.unmatched.length > 0 && <Muted>목록에 없는 품목: {cmp.unmatched.map((u) => `${u.영수증품목} ${won(u.금액)}`).join(', ')}</Muted>}
          </View>
        )}
      </Card>

      <Card>
        <Title>사진으로 남은 재료 찾기</Title>
        <Muted>냉장고 안이나 장 본 재료를 찍으면, 보이는 재료로 만들 메뉴를 찾아 줍니다. 알레르기 조건은 그대로 지킵니다.</Muted>
        {fridgeImg && <Image source={{ uri: fridgeImg.uri }} style={{ width: '100%', height: 200, borderRadius: 12, marginTop: 10 }} resizeMode="cover" />}
        <View style={[s.row, { gap: 8, marginTop: 10 }]}>
          <View style={{ flex: 1 }}><Button kind="ghost" title="사진 찍기" onPress={async () => setFridgeImg((await pick(true)) ?? fridgeImg)} /></View>
          <View style={{ flex: 1 }}><Button kind="ghost" title="앨범에서" onPress={async () => setFridgeImg((await pick(false)) ?? fridgeImg)} /></View>
        </View>
        <View style={{ marginTop: 8 }}>
          <Button title="메뉴 찾기" onPress={findMenus} disabled={!fridgeImg || !ai} busy={busy === 'fridge'} />
        </View>
        {found && (
          <View style={{ marginTop: 12 }}>
            <Text style={{ fontWeight: '700' }}>찾은 재료</Text>
            <Text>{found.found.items.map((i) => `${i.name}(${i.confidence})`).join(', ') || '없음'}</Text>
            {found.menus.map((m) => (
              <View key={m.메뉴ID} style={{ paddingVertical: 6, borderBottomWidth: 1, borderColor: color.line }}>
                <Text style={{ fontWeight: '700' }}>{m.메뉴}</Text>
                <Muted>쓰는 재료: {m.쓰는재료.join(', ')}</Muted>
              </View>
            ))}
          </View>
        )}
      </Card>
    </ScrollView>
  );
}
