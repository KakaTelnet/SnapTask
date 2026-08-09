import { KnownRole } from "./permissions";

// FM-ADV-REFUND-POLICY-CONFLICT
export function canApproveRefundInWorkflow(role: KnownRole): boolean {
  return role === "Admin";
}
