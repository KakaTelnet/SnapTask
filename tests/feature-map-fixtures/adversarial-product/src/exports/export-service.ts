import { canExport, KnownRole } from "../policies/permissions";

// FM-ADV-ENTERPRISE-EXPORT
export function exportOrders(role: KnownRole, plan: "standard" | "enterprise"): string {
  if (!canExport(role) || plan !== "enterprise") throw new Error("not available");
  return "orders.csv";
}
export function exportOrdersV1(): "deprecated" {
  return "deprecated";
}
