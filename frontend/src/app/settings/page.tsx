import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { RequireLogin } from "@/components/RequireLogin";
import { SettingsView } from "./settings-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <RequireLogin>
          <SettingsView />
        </RequireLogin>
      </BrowserOnly>
    </Suspense>
  );
}
