import { useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';

import { api, ApiError, setBase } from '../api';
import { guessServer, store } from '../store';
import { color } from '../theme';
import type { FeedbackItem } from '../types';
import { Button, Card, Label, Muted, Notice, Title, s } from '../ui';

type Props = {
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
        <Title>내 기록</Title>
        <Text>
          {p.feedback.length}건 (좋아요 {likes}, 별로예요·바꿈 {p.feedback.length - likes})
        </Text>
        <Muted>기록이 20건 넘게 쌓이면 선호를 학습합니다. 늘 많은 쪽으로 답하는 기준보다 나을 때만 추천에 씁니다.</Muted>
        <View style={{ marginTop: 10 }}>
          <Button kind="ghost" title="선호 학습 결과 보기" onPress={train} busy={busy} />
        </View>
        {pref && <Notice text={pref} />}
        {p.feedback.slice(-8).reverse().map((f) => (
          <Text key={f.at} style={{ color: color.gray, fontSize: 12 }}>
            {new Date(f.at).toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })} {f.menu}{' '}
            {f.label ? '좋아요' : '별로예요'}
          </Text>
        ))}
        <View style={{ marginTop: 10 }}>
          <Button
            kind="danger"
            title="내 기록 모두 지우기"
            onPress={async () => {
              await store.clearAll();
              p.setFeedback([]);
              setPref('이 휴대폰에 저장한 조건과 기록을 지웠습니다.');
            }}
          />
        </View>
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
          회원 가입이 없습니다. 조건과 기록은 이 휴대폰 안에만 저장됩니다. 사진은 읽을 때만 서버를 거쳐 Claude API로 보내고 저장하지 않습니다.
        </Text>
      </Card>
    </ScrollView>
  );
}
