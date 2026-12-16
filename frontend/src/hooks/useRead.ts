import { useEffect, useState } from "react";

interface ReadState<T> {
  key: string | null;
  data: T | null;
  loading: boolean;
  error: string | null;
}

/** key 含项目、资源及刷新代次。切换时立即隐藏旧数据，迟到的请求不参与渲染。 */
export function useRead<T>(key: string | null, load: () => Promise<T>): ReadState<T> {
  const [result, setResult] = useState<ReadState<T>>();
  useEffect(() => {
    if (!key) {
      setResult(undefined);
      return;
    }
    let current = true;
    load().then(data => {
      if (current) setResult({ key, data, loading: false, error: null });
    }).catch((error: unknown) => {
      if (current) setResult({ key, data: null, loading: false,
        error: error instanceof Error ? error.message : "读取失败" });
    });
    return () => { current = false; };
  }, [key]);
  return result?.key === key ? result : {key, data: null, loading: !!key, error: null};
}
