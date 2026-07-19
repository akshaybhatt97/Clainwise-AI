export function navigateTo(path: string) {
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function getRoute() {
  const pathname = window.location.pathname;
  if (pathname === "/") {
    return { name: "dashboard" as const };
  }

  if (pathname === "/analytics") {
    return { name: "analytics" as const };
  }

  const claimMatch = pathname.match(/^\/claims\/([^/]+)$/);
  if (claimMatch) {
    return { name: "claim-detail" as const, claimId: decodeURIComponent(claimMatch[1]) };
  }

  return { name: "dashboard" as const };
}
