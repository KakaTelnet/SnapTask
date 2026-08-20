import { exportOrders, exportOrdersV1 } from "../exports/export-service";
import { refundOrder } from "../services/order-service";

// FM-ADV-API-REFUND
export const apiRoutes = {
  "POST /api/orders/:id/refund": refundOrder,
  "GET /api/v2/orders/export": exportOrders,
  // FM-ADV-EXPORT-V1
  "GET /api/v1/orders/export": exportOrdersV1
};
