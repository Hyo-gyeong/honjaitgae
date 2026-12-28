import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { RequireLogin } from "@/components/RequireLogin";
import { AverageView } from "./average-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <RequireLogin>
          <AverageView />
        </RequireLogin>
      </BrowserOnly>
    </Suspense>
  );
}
