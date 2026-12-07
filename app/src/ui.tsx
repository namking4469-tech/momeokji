import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View, type ViewStyle } from 'react-native';

import { color, radius } from './theme';

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[s.card, style]}>{children}</View>;
}

export function Title({ children }: { children: ReactNode }) {
  return <Text style={s.title}>{children}</Text>;
}

export function Label({ children }: { children: ReactNode }) {
  return <Text style={s.label}>{children}</Text>;
}

export function Muted({ children }: { children: ReactNode }) {
  return <Text style={s.muted}>{children}</Text>;
}

export function Button({
  title,
  onPress,
  kind = 'primary',
  disabled,
  busy,
  small,
}: {
  title: string;
  onPress: () => void;
  kind?: 'primary' | 'ghost' | 'danger';
  disabled?: boolean;
  busy?: boolean;
  small?: boolean;
}) {
  const off = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      onPress={off ? undefined : onPress}
      style={({ pressed }) => [
        s.btn,
        small && s.btnSmall,
        kind === 'primary' && s.btnPrimary,
        kind === 'ghost' && s.btnGhost,
        kind === 'danger' && s.btnDanger,
        off && { opacity: 0.5 },
        pressed && { opacity: 0.8 },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={kind === 'primary' ? color.white : color.green} />
      ) : (
        <Text style={[s.btnText, small && { fontSize: 13 }, kind !== 'primary' && { color: kind === 'danger' ? color.red : color.green }]}>
          {title}
        </Text>
      )}
    </Pressable>
  );
}

export function Chip({ label, on, onPress, warn }: { label: string; on: boolean; onPress: () => void; warn?: boolean }) {
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityState={{ checked: on }}
      onPress={onPress}
      style={[s.chip, on && (warn ? s.chipWarn : s.chipOn)]}
    >
      <Text style={[s.chipText, on && { color: warn ? color.red : color.green, fontWeight: '700' }]}>{label}</Text>
    </Pressable>
  );
}

export function Segmented<T extends string | number | null>({
  items,
  value,
  onChange,
}: {
  items: { label: string; value: T }[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <View style={s.seg}>
      {items.map((it) => (
        <Pressable
          key={String(it.value)}
          accessibilityRole="radio"
          accessibilityState={{ selected: it.value === value }}
          onPress={() => onChange(it.value)}
          style={[s.segItem, it.value === value && s.segOn]}
        >
          <Text style={[s.segText, it.value === value && { color: color.white, fontWeight: '700' }]}>{it.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export function Stepper({ value, min, max, step = 1, onChange, unit }: {
  value: number; min: number; max: number; step?: number; onChange: (v: number) => void; unit: string;
}) {
  return (
    <View style={s.stepper}>
      <Pressable accessibilityLabel="줄이기" onPress={() => onChange(Math.max(min, value - step))} style={s.stepBtn}>
        <Text style={s.stepSign}>−</Text>
      </Pressable>
      <Text style={s.stepValue}>
        {value.toLocaleString('ko-KR')}
        {unit}
      </Text>
      <Pressable accessibilityLabel="늘리기" onPress={() => onChange(Math.min(max, value + step))} style={s.stepBtn}>
        <Text style={s.stepSign}>+</Text>
      </Pressable>
    </View>
  );
}

export function Notice({ text, tone = 'info' }: { text: string; tone?: 'info' | 'warn' | 'ok' }) {
  const bg = tone === 'warn' ? color.redLight : tone === 'ok' ? color.leafLight : color.mint;
  return (
    <View style={[s.notice, { backgroundColor: bg }]}>
      <Text style={{ color: color.ink, lineHeight: 20 }}>{text}</Text>
    </View>
  );
}

export const s = StyleSheet.create({
  card: {
    backgroundColor: color.white,
    borderRadius: radius.card,
    borderWidth: 2,
    borderColor: color.green,
    padding: 14,
    marginBottom: 12,
  },
  title: { fontSize: 18, fontWeight: '800', color: color.green, marginBottom: 8 },
  label: { fontSize: 14, fontWeight: '700', color: color.green, marginTop: 12, marginBottom: 6 },
  muted: { fontSize: 12, color: color.gray, lineHeight: 18 },
  btn: { borderRadius: radius.button, paddingVertical: 13, paddingHorizontal: 16, alignItems: 'center', justifyContent: 'center' },
  btnSmall: { paddingVertical: 7, paddingHorizontal: 10 },
  btnPrimary: { backgroundColor: color.green },
  btnGhost: { backgroundColor: color.mint, borderWidth: 1, borderColor: color.leaf },
  btnDanger: { backgroundColor: color.redLight },
  btnText: { color: color.white, fontWeight: '700', fontSize: 15 },
  chip: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: radius.chip,
    borderWidth: 1,
    borderColor: color.line,
    backgroundColor: color.white,
    marginRight: 6,
    marginBottom: 6,
  },
  chipOn: { backgroundColor: color.leafLight, borderColor: color.leaf },
  chipWarn: { backgroundColor: color.redLight, borderColor: color.red },
  chipText: { fontSize: 13, color: color.ink },
  seg: { flexDirection: 'row', backgroundColor: color.mint, borderRadius: radius.button, padding: 3 },
  segItem: { flex: 1, paddingVertical: 8, borderRadius: 10, alignItems: 'center' },
  segOn: { backgroundColor: color.green },
  segText: { color: color.green, fontSize: 14 },
  stepper: { flexDirection: 'row', alignItems: 'center', backgroundColor: color.mint, borderRadius: radius.button },
  stepBtn: { width: 44, height: 40, alignItems: 'center', justifyContent: 'center' },
  stepSign: { fontSize: 22, color: color.green, fontWeight: '700' },
  stepValue: { flex: 1, textAlign: 'center', fontSize: 16, fontWeight: '700', color: color.ink },
  notice: { borderRadius: 12, padding: 12, marginBottom: 10 },
  row: { flexDirection: 'row', alignItems: 'center' },
  wrap: { flexDirection: 'row', flexWrap: 'wrap' },
});
