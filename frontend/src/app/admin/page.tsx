import { Suspense } from "react";
import { BrowserOnly, Loading } from "@/components/BrowserOnly";
import { AdminView } from "./admin-view";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BrowserOnly>
        <AdminView />
      </BrowserOnly>
    </Suspense>
  );
}
