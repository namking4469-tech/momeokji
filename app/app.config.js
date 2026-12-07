// 깃허브 Pages처럼 하위 주소(/momeokji)에 올릴 때만 EXPO_BASE_URL을 준다.
module.exports = ({ config }) => {
  const baseUrl = process.env.EXPO_BASE_URL;
  if (!baseUrl) return config;
  return { ...config, experiments: { ...(config.experiments || {}), baseUrl } };
};
