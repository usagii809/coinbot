declare const __APP_VERSION__: string;
declare const __APP_SHA__: string;
declare const __APP_BUILT_AT__: number;

/** 예) v0.1.1 (package.json 버전 = README 업데이트 내역 번호) */
export const APP_VERSION: string = typeof __APP_VERSION__ === "string" ? __APP_VERSION__ : "dev";
export const APP_SHA: string = typeof __APP_SHA__ === "string" ? __APP_SHA__ : "";
export const APP_BUILT_AT: number = typeof __APP_BUILT_AT__ === "number" ? __APP_BUILT_AT__ : 0;
