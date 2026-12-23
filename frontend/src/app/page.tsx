import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { RequireLogin } from "@/components/RequireLogin";
import { HomeView } from "./home-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <RequireLogin>
          <HomeView />
        </RequireLogin>
      </BrowserOnly>
    </Suspense>
  );
}
