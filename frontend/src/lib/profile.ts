// 캐릭터·이름·테마 설정. 로그인 방식을 정하기 전까지 브라우저에만 저장한다.
export const BREEDS = [
  { id: "shiba", name: "시바견" }, { id: "bichon", name: "비숑 프리제" }, { id: "maltese", name: "말티즈" },
  { id: "jindo", name: "진돗개" }, { id: "pom", name: "포메라니안" }, { id: "mix", name: "믹스견" },
  { id: "poodle", name: "푸들" }, { id: "corgi", name: "웰시코기" }, { id: "chi", name: "치와와" },
  { id: "yorkie", name: "요크셔테리어" }, { id: "golden", name: "골든리트리버" },
] as const;

export type Expr = "smile" | "neutral" | "puzzled" | "cry";
export type Profile = { breed: string; name: string };

const KEY = "honja-profile";
export const DEFAULT: Profile = { breed: "shiba", name: "혼자" };

export function loadProfile(): Profile {
  try {
    return { ...DEFAULT, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return DEFAULT;
  }
}

export function saveProfile(p: Profile) {
  localStorage.setItem(KEY, JSON.stringify(p));
}

// 부르는 말: 받침이 있으면 "아", 없으면 "야" (혼자야, 콩이야 / 별아)
export function callName(name: string) {
  const code = name.charCodeAt(name.length - 1) - 0xac00;
  const batchim = code >= 0 && code <= 11171 && code % 28 !== 0;
  return `${name}${batchim ? "아" : "야"}`;
}

export type Theme = "system" | "light" | "dark";

// 테마를 저장하고 바로 적용한다. system이면 기기 설정을 따른다
export function applyTheme(t: Theme) {
  if (t === "system") localStorage.removeItem("honja-theme");
  else localStorage.setItem("honja-theme", t);
  const dark = t === "dark" || (t === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
}

export const charSrc = (breed: string, expr: Expr, dark = false) => `/characters/${breed}_${expr}${dark ? "_dark" : ""}.png`;
