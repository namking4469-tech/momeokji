import { useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';

import { api, ApiError, setBase } from '../api';
import { guessServer, store } from '../store';
import { color } from '../theme';
import type { FeedbackItem, Member } from '../types';
import { Button, Card, Label, Muted, Notice, Title, s } from '../ui';

type Props = {
  member: Member;
  onReset: (m: Member) => void;
  onLeave: () => void;
  server: string;
  setServer: (u: string) => void;
  feedback: FeedbackItem[];
  setFeedback: (f: FeedbackItem[]) => void;
  onReconnect: () => void;
  status: string;
};

export default function MeScreen(p: Props) {
  const [url, setUrl] = useState(p.server);
  const [pref, setPref] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const m = p.member;
  const likes = p.feedback.filter((f) => f.label === 1).length;

  async function train() {
    setBusy(true);
    try {
      const r = await api.preference(p.feedback);
      setPref(r.message);
    } catch (e) {
      setPref(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
      <Card>
        <Title>{m.kind === 'guest' ? '손님 기록' : `${m.name} 님의 기록`}</Title>
        <Text>
          {p.feedback.length}건 (좋아요 {likes}, 별로예요·바꿈 {p.feedback.length - likes})
        </Text>
        <Muted>기록이 20건 넘게 쌓이면 선호를 학습합니다. 늘 많은 쪽으로 답하는 기준보다 나을 때만 추천에 씁니다.</Muted>
        <View style={{ marginTop: 10 }}>
          <Button kind="ghost" title="선호 학습 결과 보기" onPress={train} busy={busy} />
        </View>
        {pref && <Notice text={pref} />}
        {p.feedback.slice(-8).reverse().map((f, i) => (
          // 시연 자료는 모두 같은 시각(0)을 갖고 있어 시각만으로는 key가 겹친다.
          <Text key={`${i}-${f.at}-${f.menu_id}`} style={{ color: color.gray, fontSize: 12 }}>
            {new Date(f.at).getTime() === 0
              ? '시연 자료'
              : new Date(f.at).toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })}{' '}
            {f.menu} {f.label ? '좋아요' : '별로예요'}
          </Text>
        ))}
        {m.kind === 'demo' ? (
          <View style={{ marginTop: 10 }}>
            <Button
              kind="ghost"
              title="시연을 처음 상태로 되돌리기"
              onPress={async () => {
                try {
                  const d = (await api.members()).members.find((x) => x.id === m.id);
                  if (d) p.onReset(await store.startDemo(d));
                } catch (e) {
                  setPref(e instanceof ApiError ? e.message : String(e));
                }
              }}
            />
            <Muted>시연 중에 남긴 기록과 바꾼 조건을 버리고 이 회원의 처음 조건과 기록으로 돌아갑니다.</Muted>
          </View>
        ) : (
          <View style={[s.row, { gap: 8, marginTop: 10 }]}>
            <View style={{ flex: 1 }}>
              <Button
                kind="ghost"
                title="기록 지우기"
                onPress={async () => {
                  await store.clearFeedback();
                  p.setFeedback([]);
                  setPref('좋아요·별로예요 기록을 지웠습니다. 조건은 그대로 둡니다.');
                }}
              />
            </View>
            {m.kind === 'user' && (
              <View style={{ flex: 1 }}>
                <Button kind="danger" title="회원 탈퇴" onPress={() => setConfirm(true)} />
              </View>
            )}
          </View>
        )}
        {confirm && (
          <View style={{ marginTop: 10 }}>
            <Notice tone="warn" text={`${m.name} 님의 조건과 기록을 이 휴대폰에서 모두 지웁니다. 되돌릴 수 없습니다.`} />
            <View style={[s.row, { gap: 8 }]}>
              <View style={{ flex: 1 }}>
                <Button
                  kind="danger"
                  title="지우고 나가기"
                  onPress={async () => {
                    await store.deleteMember(m.id);
                    p.onLeave();
                  }}
                />
              </View>
              <View style={{ flex: 1 }}>
                <Button kind="ghost" title="그만두기" onPress={() => setConfirm(false)} />
              </View>
            </View>
          </View>
        )}
      </Card>

      <Card>
        <Title>서버</Title>
        <Text>{p.status}</Text>
        <Label>서버 주소</Label>
        <TextInput
          accessibilityLabel="서버 주소"
          value={url}
          onChangeText={setUrl}
          autoCapitalize="none"
          autoCorrect={false}
          style={{ backgroundColor: color.mint, borderRadius: 12, padding: 10 }}
        />
        <Muted>휴대폰과 PC가 같은 와이파이에 있어야 합니다. PC에서 API 서버를 켜고 그 PC의 주소:8000 을 넣으세요.</Muted>
        <View style={[s.row, { gap: 8, marginTop: 10 }]}>
          <View style={{ flex: 1 }}>
            <Button
              title="저장하고 연결"
              onPress={async () => {
                setBase(url);
                await store.saveServer(url);
                p.setServer(url);
                p.onReconnect();
              }}
            />
          </View>
          <View style={{ flex: 1 }}>
            <Button kind="ghost" title="기본값" onPress={() => setUrl(guessServer())} />
          </View>
        </View>
      </Card>

      <Card>
        <Title>안내</Title>
        <Text style={{ lineHeight: 21 }}>
          알레르기는 점수로 다루지 않고 후보에서 무조건 뺍니다. 간장·고추장·된장·굴소스 같은 양념의 성분도 검사합니다. 가공식품의 성분은 제품마다 다르니
          포장지 표시를 꼭 확인하세요.
        </Text>
        <Text style={{ lineHeight: 21, marginTop: 8 }}>
          영양 수치는 재료 표준값으로 어림한 일반 정보입니다. 질환 때문에 식단을 관리해야 한다면 의사나 영양사와 상의하세요.
        </Text>
        <Text style={{ lineHeight: 21, marginTop: 8 }}>
          회원가입은 별명만 받고, 회원과 조건, 기록은 이 휴대폰 안에만 저장됩니다. 서버가 내주는 회원 정보는 지어낸 시연 회원뿐입니다. 사진은 읽을 때만
          서버를 거쳐 Claude API로 보내고 저장하지 않습니다.
        </Text>
      </Card>
    </ScrollView>
  );
}
