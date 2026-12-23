import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { RequireLogin } from "@/components/RequireLogin";
import { ReportsView } from "./reports-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <RequireLogin>
          <ReportsView />
        </RequireLogin>
      </BrowserOnly>
    </Suspense>
  );
}
