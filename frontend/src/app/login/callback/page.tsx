import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { CallbackView } from "./callback-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <CallbackView />
      </BrowserOnly>
    </Suspense>
  );
}
