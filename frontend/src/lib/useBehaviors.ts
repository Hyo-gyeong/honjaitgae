"use client";

import { useEffect, useState } from "react";
import { api, type Behavior } from "./api";

let cache: Behavior[] | null = null;

export function useBehaviors() {
  const [list, setList] = useState<Behavior[] | null>(cache);
  useEffect(() => {
    if (!cache) api<Behavior[]>("/behaviors").then((b) => setList((cache = b))).catch(() => setList([]));
  }, []);
  return list;
}
