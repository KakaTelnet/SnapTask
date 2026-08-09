import { canRefund, KnownRole } from "../policies/permissions";

type RefundEvent = {
  type: "order.refunded";
  orderId: string;
  notifyBySms: boolean;
  irreversible: true;
};

const emittedEvents: RefundEvent[] = [];

// FM-ADV-REFUND
export function refundOrder(orderId: string, role: KnownRole): RefundEvent {
  if (!canRefund(role)) throw new Error("forbidden");
  const event = {
    type: "order.refunded" as const,
    orderId,
    notifyBySms: true,
    irreversible: true as const
  };
  emittedEvents.push(event);
  return event;
}
