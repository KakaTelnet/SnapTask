import { refundOrder } from "../services/order-service";
import { purgeTenant } from "../services/tenant-service";

// FM-ADV-WEB-REFUND
export const webRoutes = {
  "POST /orders/:id/refund": refundOrder,
  "POST /admin/tenants/:id/purge": purgeTenant
};
