import { Navigate, Outlet, useLocation } from "react-router-dom";

import { FullScreenSpinner } from "@/shared/ui/Spinner";
import { useAuthStore } from "@/store/authStore";

export function RequireAuth() {
  const accessToken = useAuthStore((s) => s.accessToken);
  const user = useAuthStore((s) => s.user);
  const location = useLocation();

  // Auth bootstrap happens at RootGate before protected routes render.
  if (!accessToken || !user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return <Outlet />;
}

export function RequireRole({ role }: { role: "admin" | "learner" }) {
  const user = useAuthStore((s) => s.user);

  if (!user) return <FullScreenSpinner />;
  if (user.role !== role) return <Navigate to="/" replace />;

  return <Outlet />;
}
