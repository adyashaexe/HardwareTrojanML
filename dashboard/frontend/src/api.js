export const getJSON = async (url) => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} failed: ${r.status}`);
  return r.json();
};

export const wsURL = (path, params) => {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}${path}?${new URLSearchParams(params)}`;
};
