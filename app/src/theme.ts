export const color = {
  ink: '#1f2a1a',
  green: '#2f3d2a',
  leaf: '#7fa35f',
  leafLight: '#cfe3bf',
  mint: '#e6efdc',
  cream: '#f7f3e8',
  white: '#ffffff',
  red: '#c8553d',
  redLight: '#f6ddd6',
  gray: '#6b7a5e',
  line: '#d9d3c3',
};

export const radius = { card: 16, chip: 999, button: 12 };

export const won = (n: number | null | undefined) =>
  n == null ? '-' : `${Math.round(n).toLocaleString('ko-KR')}원`;
