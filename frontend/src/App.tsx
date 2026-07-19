import { useEffect, useState } from "react";

import { AnalyticsPage } from "./pages/AnalyticsPage";
import { ClaimsDashboard } from "./pages/ClaimsDashboard";
import { ClaimDetailPage } from "./pages/ClaimDetailPage";
import { getRoute } from "./lib/router";

function App() {
  const [route, setRoute] = useState(getRoute());

  useEffect(() => {
    function handleRouteChange() {
      setRoute(getRoute());
    }

    window.addEventListener("popstate", handleRouteChange);
    return () => {
      window.removeEventListener("popstate", handleRouteChange);
    };
  }, []);

  if (route.name === "claim-detail") {
    return <ClaimDetailPage claimId={route.claimId} />;
  }

  if (route.name === "analytics") {
    return <AnalyticsPage />;
  }

  return <ClaimsDashboard />;
}

export default App;
