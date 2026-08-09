import { KnownRole } from "./permissions";
import { refundOrder } from "../services/order-service";

// FM-ADV-REFUND-POLICY-CONFLICT
export function canApproveRefundInWorkflow(role: KnownRole): boolean {
  return role === "Admin";
}

export function refundOrderViaWorkflow(orderId: string, role: KnownRole) {
  if (!canApproveRefundInWorkflow(role)) throw new Error("forbidden");
  return refundOrder(orderId, role);
}
