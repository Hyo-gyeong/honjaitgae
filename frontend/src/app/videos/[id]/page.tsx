import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { RequireLogin } from "@/components/RequireLogin";
import { VideoView } from "./video-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <RequireLogin>
          <VideoView />
        </RequireLogin>
      </BrowserOnly>
    </Suspense>
  );
}
