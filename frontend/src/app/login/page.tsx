import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { LoginView } from "./login-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <LoginView />
      </BrowserOnly>
    </Suspense>
  );
}
