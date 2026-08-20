import { refundOrderViaWorkflow } from "../policies/refund-workflow";
import { purgeTenant } from "../services/tenant-service";

// FM-ADV-WEB-REFUND
export const webRoutes = {
  "POST /orders/:id/refund": refundOrderViaWorkflow,
  "POST /admin/tenants/:id/purge": purgeTenant
};
